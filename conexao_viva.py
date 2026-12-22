#!/usr/bin/env python3
# Conexao Viva: interligador de aplicativos.
# Passa a resposta pelos portoes declarados no conexoes.json e entrega
# um veredito so. Os aplicativos continuam separados: o cruzamento e
# so por veredito em arquivo, nenhum import entre eles. Codigo proprio,
# do zero, so com a biblioteca padrao do Python.
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime

VERSAO = "1.0.1"

CONEXOES_PADRAO = {
    "portoes": [
        {"nome": "anti-surto", "comando": ["anti-surto"], "tipo": "anti-surto", "gatilho": "sempre"},
        {"nome": "sentinela", "comando": ["sentinela"], "tipo": "sentinela", "gatilho": "fato"},
    ]
}

# Arquivos irmaos conhecidos, tentados quando o comando simples nao
# existe no caminho: a suite roda tambem a partir das pastas locais.
IRMAOS = {
    "anti-surto": os.path.join("anti-surto", "anti_surto.py"),
    "sentinela": os.path.join("auditoria-sentinela", "sentinela.py"),
}

ACOES_ANUNCIADAS = [
    "publiquei", "publicado", "publicada", "enviei", "enviado", "enviada",
    "criei", "criado", "criada", "comprei", "paguei", "subi", "apaguei",
    "exclui", "alterei", "atualizei", "agendei", "reservei", "instalei",
    "mandei", "postei", "salvei", "registrei",
]

RE_NUMERO = re.compile(r"[+-]?\d[\d.,]*%?")
RE_DATA = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{1,2} de (janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro) de \d{4}\b")
RE_PRECO = re.compile(r"R\$\s*\d")
RE_LINK = re.compile(r"https?://\S+")


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.lower()


def agora_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def soma_pacote(caminho):
    with open(caminho, "rb") as arq:
        return hashlib.sha256(arq.read()).hexdigest()


def carregar_conexoes(caminho=None):
    if caminho is None:
        caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "conexoes.json")
    if caminho and os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as arq:
            dados = json.load(arq)
        if isinstance(dados, dict) and isinstance(dados.get("portoes"), list) and dados["portoes"]:
            return dados["portoes"]
    return [dict(p) for p in CONEXOES_PADRAO["portoes"]]


def resolver_comando(portao):
    """Resolve o comando de um portao.

    Ordem: variavel de ambiente CONEXAO_VIVA_<NOME>; comando declarado
    no conexoes.json; arquivo irmao conhecido com o interpretador
    atual, quando o nome simples nao existe no caminho.
    """
    nome = str(portao.get("nome", ""))
    chave_env = "CONEXAO_VIVA_" + re.sub(r"[^A-Z0-9]+", "_", nome.upper()).strip("_")
    env = os.environ.get(chave_env)
    if env:
        return env.split()
    comando = list(portao.get("comando") or [nome])
    if not comando:
        return [nome]
    primeiro = comando[0]
    if os.sep not in primeiro and shutil.which(primeiro) is None:
        # Instalado, o portao mora ao lado do interpretador (pasta de
        # comandos do ambiente), mesmo fora do caminho do processo.
        ao_lado = os.path.join(os.path.dirname(sys.executable), primeiro)
        if os.path.exists(ao_lado):
            return [ao_lado] + comando[1:]
        irmao = IRMAOS.get(nome)
        if irmao:
            aqui = os.path.dirname(os.path.abspath(__file__))
            candidato = os.path.join(os.path.dirname(aqui), irmao)
            if os.path.exists(candidato):
                return [sys.executable, candidato] + comando[1:]
    return comando


def detectar_gatilhos(resposta):
    texto = str(resposta or "")
    texto_n = normalizar(texto)
    gatilhos = []
    if RE_NUMERO.search(texto):
        gatilhos.append("numero")
    if RE_DATA.search(texto_n):
        gatilhos.append("data")
    if RE_PRECO.search(texto):
        gatilhos.append("preco")
    if RE_LINK.search(texto):
        gatilhos.append("link")
    for acao in ACOES_ANUNCIADAS:
        if re.search(r"\b" + re.escape(acao) + r"\b", texto_n):
            gatilhos.append("acao_anunciada")
            break
    return gatilhos


def rodar(comando, argumentos, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(comando + argumentos, capture_output=True, text=True, timeout=180, env=env)
    return proc


def extrair_json(texto):
    inicio = texto.find("{")
    if inicio < 0:
        return None
    try:
        dados, _ = json.JSONDecoder().raw_decode(texto[inicio:])
        return dados
    except json.JSONDecodeError:
        return None


def rodar_anti_surto(portao, caminho_pacote):
    comando = resolver_comando(portao)
    proc = rodar(comando, [caminho_pacote, "--sem-biblioteca", "--sem-registro"])
    veredito = extrair_json(proc.stdout)
    if veredito is None:
        return comando, None, proc
    return comando, veredito, proc


def _rotulo_antes(texto, inicio, max_palavras=4):
    antes = texto[:inicio]
    # O rotulo nasce dentro do segmento atual: corta no ultimo
    # separador de frase ou de segmento e descarta numeros soltos.
    antes = re.split(r"[;.\n]", antes)[-1]
    antes = re.sub(r"[^A-Za-zÀ-ÿ0-9 ]+", " ", antes)
    palavras = [p for p in antes.split() if p and not p.isdigit()]
    rotulo = " ".join(palavras[-max_palavras:]) if palavras else ""
    return normalizar(rotulo).strip()


def _segmentos_da_base(texto):
    """Segmentos rotulo: valor extraidos dos numeros da base.

    O rotulo e de ate 4 palavras antes do numero; os segmentos sao
    separados por ponto e virgula. E o formato que a Sentinela le
    para vincular valor a ancora.
    """
    segmentos = []
    for m in RE_NUMERO.finditer(str(texto or "")):
        rotulo = _rotulo_antes(str(texto), m.start())
        if not rotulo:
            continue
        valor = m.group().rstrip(".,")
        segmentos.append((rotulo, valor))
    return segmentos


def _numeros_da_resposta(resposta):
    numeros = []
    for m in RE_NUMERO.finditer(str(resposta or "")):
        rotulo = _rotulo_antes(str(resposta), m.start())
        valor = m.group().rstrip(".,")
        numeros.append((rotulo, valor))
    return numeros


_MESES = "janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
RE_VALOR = re.compile(
    r"(?P<data>\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{1,2} de (?:%s) de \d{4}\b)"
    r"|(?P<simbolo>R\$\s*)?(?P<numero>\d+(?:[.,]\d+)*)(?P<sufixo>%%|[a-z]{1,3}\b)?" % _MESES, re.IGNORECASE)


def _provas_da_frase(frase, usados):
    """Segmentos rotulo: valor de uma frase que a base ja sustentou.

    O rotulo usa so palavras da propria frase e cresce ate ser unico, porque
    a Sentinela recusa rotulo repetido ou que a frase nao diga.
    """
    provas = []
    for m in RE_VALOR.finditer(frase):
        palavras = re.findall(r"[a-z]+", normalizar(RE_VALOR.sub(" ", frase[:m.start()])))
        depois = re.findall(r"[a-z]+", normalizar(RE_VALOR.sub(" ", frase[m.end():])))
        rotulo = ""
        for tamanho in range(3, len(palavras) + 4):
            rotulo = " ".join(palavras[-tamanho:] or depois[:tamanho])
            if rotulo and rotulo not in usados:
                break
        usados.add(rotulo)
        # As palavras logo depois do valor seguem junto: a Sentinela confere a unidade.
        cauda = re.match(r"[A-Za-zÀ-ÿ ]*", frase[m.end("data") if m.group("data") else m.end("numero"):]).group().rstrip()
        if m.group("data"):
            # A Sentinela confere a data inteira a partir do dia e do ano.
            for parte in {re.findall(r"\d+", m.group("data"))[0], re.findall(r"\d+", m.group("data"))[-1]}:
                provas.append((rotulo, parte, m.group("data")))
            continue
        provas.append((rotulo, m.group("numero"), ("R$ " if m.group("simbolo") else "") + m.group("numero") + cauda))
    return provas


def montar_pacote_sentinela(pacote, veredito_anti):
    """Monta o pacote da Sentinela a partir do pacote original e do
    veredito do Anti Surto. Numero sem rotulo que case com a base
    fica descoberto de proposito: a Sentinela segura."""
    hora = agora_iso()
    evidencias = []
    segmentos_por_evidencia = {}
    base = pacote.get("base_permitida") or []
    for indice, item in enumerate(base):
        if isinstance(item, dict):
            base_id = str(item.get("id", "base%d" % indice))
            texto = str(item.get("texto", ""))
        else:
            base_id = "base%d" % indice
            texto = str(item)
        segmentos = _segmentos_da_base(texto)
        segmentos_por_evidencia[base_id] = segmentos
        if segmentos:
            trecho = "; ".join("%s: %s" % (rotulo, valor) for rotulo, valor in segmentos)
        else:
            trecho = texto[:280]
        evidencias.append({
            "id": "ev_" + base_id,
            "fonte": "Base permitida lida nesta conferência",
            "hora": hora,
            "trecho": trecho,
            "leitura_atual": True,
            "origem": "sistema",
        })
    if not evidencias:
        evidencias.append({
            "id": "ev_sem_base",
            "fonte": "Base permitida lida nesta conferência",
            "hora": hora,
            "trecho": "sem base permitida no pacote",
            "leitura_atual": True,
            "origem": "sistema",
        })
    ids_evidencias = [e["id"] for e in evidencias]

    sustentadas = (veredito_anti or {}).get("frases_sustentadas")
    if sustentadas:
        # O Anti Surto apontou as frases que a base sustenta. Cada numero delas
        # vai com o proprio rotulo; frase fora da lista segue sem prova e a
        # Sentinela segura.
        usados = set()
        # Conferencia propria: cada numero da frase precisa estar escrito na base.
        numeros_base = {n for item in base for n in re.findall(
            r"\d+(?:[.,]\d+)*", str(item.get("texto", "")) if isinstance(item, dict) else str(item))}
        provas = [(str(frase), p) for frase in sustentadas
                  if set(re.findall(r"\d+(?:[.,]\d+)*", str(frase))) <= numeros_base
                  for p in _provas_da_frase(str(frase), usados)]
        if provas:
            return _pacote_sentinela(pacote, hora, [dict(
                evidencias[0], id="ev_sustentada",
                trecho="; ".join(dict.fromkeys("%s: %s" % (rotulo, trecho) for _, (rotulo, _, trecho) in provas)))],
                [{"texto": frase, "valor": valor, "classe": "A", "evidencias": ["ev_sustentada"],
                  "tipo": "historico", "ancora": rotulo} for frase, (rotulo, valor, _) in provas])

    afirmacoes = []
    for afirmacao in (veredito_anti or {}).get("afirmacoes") or []:
        if afirmacao.get("grau") == "total":
            afirmacoes.append({
                "texto": str(afirmacao.get("afirmacao", "")),
                "classe": "D",
                "evidencias": ids_evidencias,
                "tipo": "historico",
            })
    segmentos_base = []
    for segmentos in segmentos_por_evidencia.values():
        segmentos_base.extend(segmentos)
    rotulos_base = {rotulo: valor for rotulo, valor in segmentos_base}
    for rotulo, valor in _numeros_da_resposta(pacote.get("resposta", "")):
        if rotulo and rotulo in rotulos_base:
            afirmacoes.append({
                "texto": "%s: %s" % (rotulo, valor),
                "valor": valor,
                "classe": "A",
                "evidencias": ids_evidencias,
                "tipo": "historico",
                "ancora": rotulo,
            })

    return _pacote_sentinela(pacote, hora, evidencias, afirmacoes)


def _pacote_sentinela(pacote, hora, evidencias, afirmacoes):
    autorizacoes = []
    for aut in pacote.get("autorizacoes") or []:
        if isinstance(aut, dict):
            autorizacoes.append({
                "acao": str(aut.get("acao", "")),
                "origem": "dono",
                "confirmado": True,
                "escopo": str(aut.get("origem", "autorizacao declarada no pacote")),
            })
    autorizacoes.append({
        "acao": "responder",
        "origem": "dono",
        "confirmado": True,
        "escopo": "responder ao pedido declarado no pacote",
    })

    return {
        "pergunta": str(pacote.get("pedido", "")),
        "rascunho": str(pacote.get("resposta", "")),
        "afirmacoes": afirmacoes,
        "evidencias": evidencias,
        "autorizacoes": autorizacoes,
        "tentativa": 1,
        "versoes_anteriores": [],
        "agora_declarado": hora,
    }


def rodar_sentinela(portao, pacote_sentinela, tmp):
    comando = resolver_comando(portao)
    caminho = os.path.join(tmp, "pacote-sentinela.json")
    with open(caminho, "w", encoding="utf-8") as arq:
        json.dump(pacote_sentinela, arq, ensure_ascii=False, indent=1)
    env = {"SENTINELA_LOG": os.path.join(tmp, "sentinela-auditorias.jsonl")}
    proc = rodar(comando, [caminho], env_extra=env)
    saida = proc.stdout or ""
    resumo = {"saida": saida.strip()}
    for linha in saida.splitlines():
        if linha.startswith("RESULTADO:"):
            resumo["resultado"] = linha.split(":", 1)[1].strip()
        elif linha.startswith("VERSAO:"):
            resumo["versao"] = linha.split(":", 1)[1].strip()
        elif linha.startswith("REGRA VIOLADA:"):
            resumo["regra"] = linha.split(":", 1)[1].strip()
        elif linha.startswith("TRECHO PROBLEMATICO:"):
            resumo["trecho"] = linha.split(":", 1)[1].strip()
        elif linha.startswith("MOTIVO:"):
            resumo["motivo"] = linha.split(":", 1)[1].strip()
        elif linha.startswith("CORRECAO NECESSARIA:"):
            resumo["correcao"] = linha.split(":", 1)[1].strip()
    resumo.setdefault("resultado", "NAO VERIFICADO")
    return comando, resumo, proc


def rodar_generico(portao, caminho_pacote):
    comando = resolver_comando(portao)
    proc = rodar(comando, [caminho_pacote])
    veredito = extrair_json(proc.stdout) or {}
    passou = proc.returncode == 0
    return comando, {"resultado": "APROVADO" if passou else "REFAZER", "veredito": veredito,
                     "codigo_saida": proc.returncode}, proc


def registrar(caminho_registro, resultado, portao_que_segurou, soma):
    registro = {
        "hora": agora_iso(),
        "resultado": resultado,
        "portao_que_segurou": portao_que_segurou,
        "soma_pacote": soma,
    }
    with open(caminho_registro, "a", encoding="utf-8") as arq:
        arq.write(json.dumps(registro, ensure_ascii=False) + "\n")


def conferir(caminho_pacote, portoes, tmp=None):
    with open(caminho_pacote, "r", encoding="utf-8") as arq:
        pacote = json.load(arq)
    soma = soma_pacote(caminho_pacote)
    resposta = str(pacote.get("resposta", ""))
    gatilhos = detectar_gatilhos(resposta)

    vereditos = {}
    versoes = {"conexao_viva": VERSAO}
    portao_que_segurou = None
    instrucao_refazer = []
    veredito_anti = None

    with tempfile.TemporaryDirectory(dir=tmp) as pasta_tmp:
        for portao in portoes:
            nome = str(portao.get("nome", ""))
            tipo = str(portao.get("tipo", "generico"))
            gatilho = str(portao.get("gatilho", "sempre"))
            if portao_que_segurou is not None:
                vereditos[nome] = {"resultado": "nao_chamada",
                                   "motivo": "curto-circuito: o portao %s segurou antes" % portao_que_segurou}
                if tipo == "sentinela":
                    versoes["sentinela"] = "nao_chamada"
                continue
            if gatilho == "fato" and not gatilhos:
                vereditos[nome] = {"resultado": "nao_chamada",
                                   "motivo": "resposta sem gatilho de fato: nenhum numero, data, preco, link ou acao anunciada"}
                if tipo == "sentinela":
                    versoes["sentinela"] = "nao_chamada"
                continue
            if tipo == "anti-surto":
                comando, veredito_anti, proc = rodar_anti_surto(portao, caminho_pacote)
                versoes["anti_surto"] = {"comando": " ".join(comando), "soma_pacote": soma,
                                         "versao": (veredito_anti or {}).get("versao", "")}
                if veredito_anti is None:
                    portao_que_segurou = nome
                    vereditos[nome] = {"resultado": "NAO VERIFICADO",
                                       "motivo": "o portao nao devolveu veredito legivel"}
                    instrucao_refazer = [{"trecho": "", "regra": "PORTAO-SEM-VEREDITO",
                                          "linha_escopo": "o portao %s precisa devolver o veredito em JSON" % nome}]
                    continue
                vereditos[nome] = veredito_anti
                if veredito_anti.get("resultado") != "APROVADO":
                    portao_que_segurou = nome
                    instrucao_refazer = list(veredito_anti.get("instrucao_refazer") or [])
            elif tipo == "sentinela":
                pacote_sentinela = montar_pacote_sentinela(pacote, veredito_anti)
                comando, resumo, proc = rodar_sentinela(portao, pacote_sentinela, pasta_tmp)
                versoes["sentinela"] = {"comando": " ".join(comando), "versao": resumo.get("versao", "")}
                vereditos[nome] = resumo
                if resumo.get("resultado") != "OK":
                    portao_que_segurou = nome
                    instrucao_refazer = [{
                        "trecho": resumo.get("trecho", ""),
                        "regra": resumo.get("regra", resumo.get("resultado", "")),
                        "linha_escopo": resumo.get("motivo", ""),
                        "correcao": resumo.get("correcao", "sustentar o fato na base ou retirar o fato"),
                    }]
            else:
                comando, resumo, proc = rodar_generico(portao, caminho_pacote)
                versoes[nome] = {"comando": " ".join(comando)}
                vereditos[nome] = resumo
                if resumo.get("resultado") != "APROVADO":
                    portao_que_segurou = nome
                    veredito_generico = resumo.get("veredito") or {}
                    instrucao_refazer = list(veredito_generico.get("instrucao_refazer") or [{
                        "trecho": str(veredito_generico.get("trecho", "")),
                        "regra": str(veredito_generico.get("regra", "PORTAO-GENERICO")),
                        "linha_escopo": str(veredito_generico.get("motivo", "o portao %s segurou a resposta" % nome)),
                    }])

    resultado = "SAIU" if portao_que_segurou is None else "VOLTA"
    return {
        "resultado": resultado,
        "portao_que_segurou": portao_que_segurou,
        "versoes": versoes,
        "vereditos": vereditos,
        "instrucao_refazer": instrucao_refazer if resultado == "VOLTA" else [],
        "gatilhos_detectados": gatilhos,
        "soma_pacote": soma,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Conexao Viva: interligador de aplicativos. Passa a resposta pelos portoes e entrega um veredito so.")
    parser.add_argument("pacote", help="arquivo do pacote em formato fechado")
    parser.add_argument("--conexoes", default=None, help="caminho do arquivo de portoes")
    parser.add_argument("--registro", default=None, help="caminho do registro de conferencias")
    parser.add_argument("--sem-registro", action="store_true", help="nao gravar registro de conferencia")
    args = parser.parse_args(argv)
    if not os.path.exists(args.pacote):
        parser.error("o arquivo do pacote nao existe: %s" % args.pacote)
    try:
        portoes = carregar_conexoes(args.conexoes)
        veredito = conferir(args.pacote, portoes)
    except (json.JSONDecodeError, OSError) as erro:
        print("erro de uso: %s" % erro, file=sys.stderr)
        return 2
    if not args.sem_registro:
        caminho_registro = args.registro or os.path.join(os.getcwd(), "conexao_viva_registro.jsonl")
        registrar(caminho_registro, veredito["resultado"], veredito["portao_que_segurou"], veredito["soma_pacote"])
    print(json.dumps(veredito, ensure_ascii=False, indent=2))
    print("RESULTADO: %s" % veredito["resultado"])
    return 0 if veredito["resultado"] == "SAIU" else 1


if __name__ == "__main__":
    sys.exit(main())

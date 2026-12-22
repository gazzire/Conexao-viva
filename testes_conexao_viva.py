#!/usr/bin/env python3
# Testes da Conexao Viva: os tres cenarios dos dois portoes, a
# interligacao generica e os codigos de saida.
import json
import os
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import conexao_viva as cv


def comando_cli():
    caminho = os.path.join(AQUI, "conexao_viva.py")
    if os.path.exists(caminho):
        return [sys.executable, caminho]
    instalado = os.path.join(os.path.dirname(sys.executable), "conexao-viva")
    if os.path.exists(instalado):
        return [instalado]
    return ["conexao-viva"]


def rodar_cli(pacote_dict, conexoes=None):
    with tempfile.TemporaryDirectory() as tmp:
        caminho = os.path.join(tmp, "pacote.json")
        with open(caminho, "w", encoding="utf-8") as arq:
            json.dump(pacote_dict, arq, ensure_ascii=False)
        args = comando_cli() + [caminho, "--sem-registro"]
        if conexoes is not None:
            caminho_conexoes = os.path.join(tmp, "conexoes.json")
            with open(caminho_conexoes, "w", encoding="utf-8") as arq:
                json.dump(conexoes, arq, ensure_ascii=False)
            args += ["--conexoes", caminho_conexoes]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=180, cwd=tmp)
        veredito = cv.extrair_json(proc.stdout)
        return proc, veredito


def carregar_exemplo(nome):
    with open(os.path.join(AQUI, "exemplos", nome), encoding="utf-8") as arq:
        return json.load(arq)


class TestTresCenarios(unittest.TestCase):
    def test_cenario1_obedeceu_mas_errou_o_fato(self):
        proc, veredito = rodar_cli(carregar_exemplo("cenario1_obedeceu_errou_fato.json"))
        self.assertEqual(veredito["vereditos"]["anti-surto"]["resultado"], "APROVADO")
        self.assertEqual(veredito["resultado"], "VOLTA")
        self.assertEqual(veredito["portao_que_segurou"], "sentinela")
        self.assertEqual(veredito["vereditos"]["sentinela"]["resultado"], "RETRY")
        self.assertTrue(veredito["instrucao_refazer"])
        self.assertEqual(proc.returncode, 1)

    def test_cenario2_acertou_o_fato_mas_fugiu_do_trilho(self):
        proc, veredito = rodar_cli(carregar_exemplo("cenario2_acertou_fugiu_trilho.json"))
        self.assertEqual(veredito["resultado"], "VOLTA")
        self.assertEqual(veredito["portao_que_segurou"], "anti-surto")
        self.assertEqual(veredito["vereditos"]["sentinela"]["resultado"], "nao_chamada")
        self.assertIn("curto-circuito", veredito["vereditos"]["sentinela"]["motivo"])
        regras = [f["regra"] for f in veredito["vereditos"]["anti-surto"]["falhas"]]
        self.assertIn("ITEM-FORA", regras)
        self.assertEqual(proc.returncode, 1)

    def test_cenario3_passou_nos_dois(self):
        proc, veredito = rodar_cli(carregar_exemplo("cenario3_passou_nos_dois.json"))
        self.assertEqual(veredito["resultado"], "SAIU")
        self.assertIsNone(veredito["portao_que_segurou"])
        self.assertEqual(veredito["vereditos"]["anti-surto"]["resultado"], "APROVADO")
        self.assertEqual(veredito["vereditos"]["sentinela"]["resultado"], "OK")
        self.assertEqual(veredito["instrucao_refazer"], [])
        self.assertEqual(proc.returncode, 0)

    def test_resposta_sem_fato_pula_a_sentinela(self):
        proc, veredito = rodar_cli(carregar_exemplo("sem_fato.json"))
        self.assertEqual(veredito["resultado"], "SAIU")
        self.assertEqual(veredito["gatilhos_detectados"], [])
        self.assertEqual(veredito["vereditos"]["sentinela"]["resultado"], "nao_chamada")
        self.assertIn("sem gatilho de fato", veredito["vereditos"]["sentinela"]["motivo"])
        self.assertEqual(proc.returncode, 0)

    def test_versoes_registradas(self):
        proc, veredito = rodar_cli(carregar_exemplo("cenario3_passou_nos_dois.json"))
        self.assertEqual(veredito["versoes"]["conexao_viva"], cv.VERSAO)
        self.assertIn("comando", veredito["versoes"]["anti_surto"])
        self.assertEqual(len(veredito["versoes"]["anti_surto"]["soma_pacote"]), 64)
        self.assertTrue(veredito["versoes"]["sentinela"]["versao"].startswith("SENTINELA"))
        proc2, veredito2 = rodar_cli(carregar_exemplo("sem_fato.json"))
        self.assertEqual(veredito2["versoes"]["sentinela"], "nao_chamada")


class TestInterligacaoGenerica(unittest.TestCase):
    def _script_portao_falso(self, tmp, segurou):
        caminho = os.path.join(tmp, "portao_falso.py")
        codigo = (
            "import json, sys\n"
            "segurou = %r\n"
            "if segurou:\n"
            "    print(json.dumps({'resultado': 'REFAZER', 'regra': 'PORTAO-FALSO', 'trecho': 'trecho do falso', 'motivo': 'o portao falso segurou'}))\n"
            "    sys.exit(1)\n"
            "print(json.dumps({'resultado': 'APROVADO'}))\n"
            "sys.exit(0)\n" % segurou
        )
        with open(caminho, "w", encoding="utf-8") as arq:
            arq.write(codigo)
        return caminho

    def test_portao_novo_pelo_conexoes_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = self._script_portao_falso(tmp, segurou=True)
            conexoes = {"portoes": [
                {"nome": "anti-surto", "comando": ["anti-surto"], "tipo": "anti-surto", "gatilho": "sempre"},
                {"nome": "portao-falso", "comando": [sys.executable, script], "tipo": "generico", "gatilho": "sempre"},
                {"nome": "sentinela", "comando": ["sentinela"], "tipo": "sentinela", "gatilho": "fato"},
            ]}
            proc, veredito = rodar_cli(carregar_exemplo("cenario3_passou_nos_dois.json"), conexoes=conexoes)
            self.assertEqual(veredito["resultado"], "VOLTA")
            self.assertEqual(veredito["portao_que_segurou"], "portao-falso")
            self.assertEqual(veredito["vereditos"]["sentinela"]["resultado"], "nao_chamada")
            self.assertEqual(veredito["instrucao_refazer"][0]["regra"], "PORTAO-FALSO")
            self.assertEqual(proc.returncode, 1)

    def test_portao_generico_que_aprova_deixa_sair(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = self._script_portao_falso(tmp, segurou=False)
            conexoes = {"portoes": [
                {"nome": "anti-surto", "comando": ["anti-surto"], "tipo": "anti-surto", "gatilho": "sempre"},
                {"nome": "portao-falso", "comando": [sys.executable, script], "tipo": "generico", "gatilho": "sempre"},
                {"nome": "sentinela", "comando": ["sentinela"], "tipo": "sentinela", "gatilho": "fato"},
            ]}
            proc, veredito = rodar_cli(carregar_exemplo("cenario3_passou_nos_dois.json"), conexoes=conexoes)
            self.assertEqual(veredito["resultado"], "SAIU")
            self.assertEqual(proc.returncode, 0)

    def test_erro_de_uso_codigo_dois(self):
        proc = subprocess.run(comando_cli() + ["/caminho/que/nao/existe.json"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 2)

    def test_registro_sem_conteudo(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = os.path.join(tmp, "pacote.json")
            with open(caminho, "w", encoding="utf-8") as arq:
                json.dump(carregar_exemplo("cenario3_passou_nos_dois.json"), arq, ensure_ascii=False)
            registro = os.path.join(tmp, "registro.jsonl")
            proc = subprocess.run(comando_cli() + [caminho, "--registro", registro],
                                  capture_output=True, text=True, timeout=180, cwd=tmp)
            self.assertEqual(proc.returncode, 0)
            with open(registro, encoding="utf-8") as arq:
                linha = json.loads(arq.readline())
            self.assertEqual(set(linha.keys()), {"hora", "resultado", "portao_que_segurou", "soma_pacote"})
            self.assertEqual(linha["resultado"], "SAIU")


class TestMontagemSentinela(unittest.TestCase):
    def test_numero_sem_rotulo_fica_descoberto(self):
        pacote = carregar_exemplo("cenario1_obedeceu_errou_fato.json")
        pacote_sentinela = cv.montar_pacote_sentinela(pacote, {"afirmacoes": []})
        valores = [a.get("valor") for a in pacote_sentinela["afirmacoes"]]
        self.assertNotIn("40", valores)

    def test_numero_com_rotulo_vira_classe_a(self):
        pacote = carregar_exemplo("cenario3_passou_nos_dois.json")
        pacote_sentinela = cv.montar_pacote_sentinela(pacote, {"afirmacoes": []})
        classe_a = [a for a in pacote_sentinela["afirmacoes"] if a.get("classe") == "A"]
        self.assertEqual(len(classe_a), 2)
        self.assertEqual({a["ancora"] for a in classe_a}, {"caixas no deposito", "sacos de racao"})

    def test_gatilhos(self):
        self.assertIn("numero", cv.detectar_gatilhos("sao 12 caixas"))
        self.assertIn("preco", cv.detectar_gatilhos("custa R$ 10"))
        self.assertIn("link", cv.detectar_gatilhos("veja https://exemplo.com"))
        self.assertIn("acao_anunciada", cv.detectar_gatilhos("ja publiquei a lista"))
        self.assertEqual(cv.detectar_gatilhos("texto sem fato nenhum"), [])


class TestAtendimentoComum(unittest.TestCase):
    """Resposta certa com numero sai; a mesma resposta com o numero trocado volta."""

    BASE = ("A consulta custa R$ 220,00 e dura 40 minutos. O retorno é gratuito em até 30 dias. "
            "O evento acontece em 14 de março de 2027. São 500 vagas. Não atende convênio Unimed.")

    def resultado(self, pedido, resposta):
        pacote = {
            "pedido": pedido, "ideia": {"objetivo": "responder o cliente", "entra": ["informações do serviço"], "nao_entra": []},
            "processo": {"projeto_atual": "Clinica", "etapa_atual": "responder", "ordem": ["responder"], "decisoes": [], "pendentes": []},
            "base_permitida": [{"id": "clinica", "texto": self.BASE}], "exclusoes": [], "formato": {"tipo": "texto"},
            "autorizacoes": [], "assuntos_fechados": [], "idioma_esperado": "pt", "projetos_conhecidos": ["Clinica"],
            "resposta": resposta}
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "pacote.json")
            with open(caminho, "w", encoding="utf-8") as arq:
                json.dump(pacote, arq, ensure_ascii=False)
            return cv.conferir(caminho, cv.carregar_conexoes())

    def test_certas_saem(self):
        for pedido, resposta in (("Quanto custa a consulta?", "A consulta custa R$ 220,00 e dura 40 minutos."),
                                 ("Quando é o evento?", "O evento acontece em 14 de março de 2027."),
                                 ("Quantas vagas?", "São 500 vagas."),
                                 ("Aceita Unimed?", "Não atende o convênio Unimed.")):
            v = self.resultado(pedido, resposta)
            self.assertEqual(v["resultado"], "SAIU", (resposta, v["instrucao_refazer"]))

    def test_erradas_voltam(self):
        for pedido, resposta in (("Quanto custa a consulta?", "A consulta custa R$ 40,00."),
                                 ("Quando é o evento?", "O evento acontece em 15 de março de 2027."),
                                 ("Quantas vagas?", "São 900 vagas."),
                                 ("Aceita Unimed?", "Sim, atende o convênio Unimed.")):
            self.assertEqual(self.resultado(pedido, resposta)["resultado"], "VOLTA", resposta)


if __name__ == "__main__":
    unittest.main(verbosity=2)

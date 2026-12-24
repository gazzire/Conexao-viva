![Conexão Viva](capa-conexao.gif)

<a href="README.md"><img src="https://img.shields.io/badge/Read%20in-English-012169?style=for-the-badge" alt="Read in English"></a>

# Conexão Viva

[![última prova](https://img.shields.io/badge/prova-ver%20a%20%C3%BAltima-brightgreen)](https://github.com/gazzire/conexao-viva/blob/prova-semanal/provas/ULTIMA.md) [![PyPI](https://img.shields.io/pypi/v/conexao-viva)](https://pypi.org/project/conexao-viva/)

Interligador de aplicativos.

```
pip install conexao-viva
```

Os testes rodam a cada mudança no código. Quando o dono dá o start, uma prova datada fica publicada neste repositório: [última prova](https://github.com/gazzire/conexao-viva/blob/prova-semanal/provas/ULTIMA.md). Se algo quebrar, a prova diz FALHOU em público. A Conexão Viva passa a resposta pelos portões declarados e entrega um veredito só: SAIU ou VOLTA, com o nome do portão que segurou e a instrução de refazer mínima.

Os aplicativos continuam separados. Nenhum portão importa o outro, nenhum conhece o outro por dentro. O cruzamento acontece só por veredito em arquivo, e quem faz a travessia é a Conexão Viva.

## Os dois portões

Anti Surto, o portão da obediência. Confere se a resposta seguiu o escopo, seguiu a ideia e não fugiu do processo: quantidade pedida, item fora da lista, etapa fora da ordem, ação sem ordem, assunto fechado. Se fugiu, segura antes de a resposta sair, aponta o trecho e manda refazer dentro do trilho.

Auditoria Sentinela, o portão da prova. Confere se o fato está provado: número, data, preço, link e ação anunciada precisam de evidência e autorização. Fato sem fonte volta para correção.

A ordem protege o custo. Primeiro o Anti Surto, rápido e determinístico. Se ele segurar, para aí: não faz sentido auditar a prova de uma resposta que já fugiu do trilho. Se ele aprovar e a resposta carregar fato, a Conexão Viva monta o pacote da Sentinela a partir do pacote original e do veredito do Anti Surto, e roda o segundo portão. Resposta sem fato para provar não paga o segundo portão: a Sentinela fica registrada como não chamada, com o motivo.

## Quanto os dois acertam juntos

Medido em 22/12/2026 com 36 respostas comuns de atendimento, escritas depois de fechar o código: de 22 para 31 acertos. Respostas certas liberadas: de 12 para 15 em 18. Respostas erradas barradas: de 10 para 16 em 18. Para isso o Anti Surto precisa devolver `frases_sustentadas` no veredito; com versão antiga, vale o comportamento anterior.

Os dois portões conferem texto. Para código de programa, a prova é teste rodando.

## O contrato de veredito

A entrada é o pacote fechado do Anti Surto, em JSON: pedido, ideia, processo, base_permitida, exclusoes, formato, autorizacoes e a resposta candidata.

A saída é o veredito combinado, em JSON:

- resultado: SAIU ou VOLTA.
- portao_que_segurou: o nome do portão que segurou, ou nulo quando a resposta sai.
- versoes: a versão da Conexão Viva, o comando usado em cada portão, a soma de conferência do pacote e a versão lida da saída da Sentinela. A prova diz exatamente contra o que a resposta foi conferida.
- vereditos: o veredito completo do Anti Surto e o resumo da Sentinela, ou o registro de não chamada com o motivo.
- instrucao_refazer: só o trecho que fugiu, a regra quebrada e a linha do escopo, para corrigir o ponto sem reescrever o resto.
- gatilhos_detectados: os gatilhos de fato encontrados na resposta.

Código de saída: 0 quando a resposta sai, 1 quando volta, 2 erro de uso.

O registro de conferências guarda só hora, resultado, portão e soma de conferência do pacote, nunca o conteúdo da resposta.

## Como interligar um aplicativo novo

Os portões moram no arquivo conexoes.json, que é dado, sem código:

```json
{
  "portoes": [
    {"nome": "anti-surto", "comando": ["anti-surto"], "tipo": "anti-surto", "gatilho": "sempre"},
    {"nome": "sentinela", "comando": ["sentinela"], "tipo": "sentinela", "gatilho": "fato"}
  ]
}
```

Um aplicativo futuro entra como linha nova nessa lista, sem mudar código. O portão genérico recebe o caminho do pacote como último argumento: código de saída 0 aprova, qualquer outro segura. Se ele imprimir um veredito em JSON com instrucao_refazer, a Conexão Viva repassa a instrução no veredito combinado.

O gatilho decide quando o portão roda: sempre, ou fato, quando a resposta carrega número, data, preço, link ou ação anunciada.

A resolução de comando segue esta ordem: a variável de ambiente CONEXAO_VIVA_<NOME>, com o nome do portão em maiúsculas; o comando declarado no conexoes.json; e, quando o nome simples não existe no caminho, o arquivo irmão conhecido da suíte, rodado com o interpretador atual.

## Instalação

```
pip install conexao-viva
```

A instalação traz os dois portões da suíte como dependências: anti-surto e auditoria-sentinela. Quem quiser um portão só, instala só ele.

## Uso

```
conexao-viva pacote.json
conexao-viva pacote.json --conexoes conexoes.json
conexao-viva pacote.json --registro registro.jsonl
conexao-viva pacote.json --sem-registro
```

Os exemplos da pasta exemplos mostram os três cenários: obedeceu mas errou o fato, a Sentinela segura; acertou o fato mas fugiu do trilho, o Anti Surto segura e a Sentinela nem é chamada; passou nos dois, a resposta sai. O exemplo sem_fato.json mostra a resposta sem fato pulando o segundo portão.

## Prova

A suíte testes_conexao_viva.py cobre os três cenários, a resposta sem fato, as versões registradas, um portão genérico novo entrando só pelo conexoes.json, os códigos de saída e o registro sem conteúdo.

```
python testes_conexao_viva.py
```

## Limites declarados

A montagem do pacote da Sentinela vincula número a evidência pelo rótulo: até 4 palavras antes do número, casando com o segmento extraído da base. Número sem rótulo que case fica descoberto de propósito, e a Sentinela segura. A Conexão Viva não inventa evidência: ela monta o pacote a partir da base permitida e do veredito do Anti Surto, e quem julga a prova é a Sentinela.

A Conexão Viva é só biblioteca padrão do Python, sem rede no caminho padrão, sem conta e sem custo. Licença MIT.

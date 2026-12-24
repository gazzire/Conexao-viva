![Conexão Viva](capa-conexao.gif)

<a href="README.pt-BR.md"><img src="https://img.shields.io/badge/Ler%20em-Portugu%C3%AAs-009c3b?style=for-the-badge" alt="Ler em Português"></a>

# Conexão Viva (Live Connection)

[![latest proof](https://img.shields.io/badge/proof-see%20the%20latest-brightgreen)](https://github.com/gazzire/conexao-viva/blob/prova-semanal/provas/ULTIMA.md) [![PyPI](https://img.shields.io/pypi/v/conexao-viva)](https://pypi.org/project/conexao-viva/)

Application connector. The tool works in Portuguese.

```
pip install conexao-viva
```

The tests run on every code change. When the owner presses start, a dated proof is published in this repository: [latest proof](https://github.com/gazzire/conexao-viva/blob/prova-semanal/provas/ULTIMA.md). If something breaks, the proof says FALHOU (failed) in public. Conexão Viva runs the answer through the declared gates and returns a single verdict: SAIU (goes out) or VOLTA (goes back), with the name of the gate that held it and the minimal instruction to redo it.

The applications stay separate. No gate imports another, none knows another's internals. They meet only through verdicts in files, and Conexão Viva is what carries them across.

## The two gates

Anti Surto, the obedience gate. Checks whether the answer followed the scope, followed the idea and did not stray from the process: requested quantity, item outside the list, step out of order, action without an order, closed subject. If it strayed, it holds the answer before it goes out, points to the passage and asks for it to be redone on track.

Auditoria Sentinela, the proof gate. Checks whether the fact is proven: number, date, price, link and announced action need evidence and authorization. A fact without a source goes back for correction.

The order protects cost. First Anti Surto, fast and deterministic. If it holds, it stops there: there is no point auditing the proof of an answer that already went off track. If it approves and the answer carries a fact, Conexão Viva builds the Sentinela package from the original package and the Anti Surto verdict, and runs the second gate. An answer with no fact to prove does not pay for the second gate: Sentinela is recorded as not called, with the reason.

## How accurate the two are together

Measured on December 22, 2026 with 36 ordinary customer service answers, written after the code was closed: from 22 to 31 correct decisions. Right answers released: from 12 to 15 out of 18. Wrong answers blocked: from 10 to 16 out of 18. For this, Anti Surto must return `frases_sustentadas` in its verdict; with an old version, the previous behavior applies.

Both gates check text. For program code, the proof is a running test.

## The verdict contract

The input is Anti Surto's closed package, in JSON: pedido, ideia, processo, base_permitida, exclusoes, formato, autorizacoes and the candidate answer.

The output is the combined verdict, in JSON:

- resultado: SAIU or VOLTA.
- portao_que_segurou: the name of the gate that held it, or null when the answer goes out.
- versoes: the Conexão Viva version, the command used for each gate, the package checksum and the version read from Sentinela's output. The proof says exactly what the answer was checked against.
- vereditos: Anti Surto's full verdict and Sentinela's summary, or the not-called record with the reason.
- instrucao_refazer: only the passage that strayed, the broken rule and the line of the scope, to fix that point without rewriting the rest.
- gatilhos_detectados: the fact triggers found in the answer.

Exit code: 0 when the answer goes out, 1 when it goes back, 2 usage error.

The check log stores only time, result, gate and package checksum, never the content of the answer.

## Connecting a new application

The gates live in the conexoes.json file, which is data, with no code:

```json
{
  "portoes": [
    {"nome": "anti-surto", "comando": ["anti-surto"], "tipo": "anti-surto", "gatilho": "sempre"},
    {"nome": "sentinela", "comando": ["sentinela"], "tipo": "sentinela", "gatilho": "fato"}
  ]
}
```

A future application comes in as a new line in this list, without changing code. The generic gate receives the package path as the last argument: exit code 0 approves, any other holds. If it prints a JSON verdict with instrucao_refazer, Conexão Viva passes the instruction on in the combined verdict.

The trigger (gatilho) decides when the gate runs: sempre (always), or fato (fact), when the answer carries a number, date, price, link or announced action.

Command resolution follows this order: the environment variable CONEXAO_VIVA_<NAME>, with the gate name in capitals; the command declared in conexoes.json; and, when the plain name is not on the path, the known sibling file of the suite, run with the current interpreter.

## Installation

```
pip install conexao-viva
```

The installation brings the suite's two gates as dependencies: anti-surto and auditoria-sentinela. If you want just one gate, install only that one.

## Usage

```
conexao-viva pacote.json
conexao-viva pacote.json --conexoes conexoes.json
conexao-viva pacote.json --registro registro.jsonl
conexao-viva pacote.json --sem-registro
```

The examples in the exemplos folder show the three scenarios: obeyed but got the fact wrong, Sentinela holds; got the fact right but went off track, Anti Surto holds and Sentinela is not even called; passed both, the answer goes out. The example sem_fato.json shows an answer with no fact skipping the second gate.

## Proof

The testes_conexao_viva.py suite covers the three scenarios, the answer with no fact, the recorded versions, a new generic gate added only through conexoes.json, the exit codes and the log without content.

```
python testes_conexao_viva.py
```

## Stated limits

Building the Sentinela package links a number to evidence by its label: up to 4 words before the number, matched against the segment extracted from the base. A number with no matching label is deliberately left uncovered, and Sentinela holds it. Conexão Viva does not invent evidence: it builds the package from the allowed base and the Anti Surto verdict, and Sentinela is the one that judges the proof.

Conexão Viva uses only the Python standard library, with no network on the default path, no account and no cost. MIT license.

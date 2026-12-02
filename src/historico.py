"""Ingestão e validação do histórico canônico da Lotofácil.

A fonte de descoberta é o CSV público da ValueFinal, que declara origem Caixa.
Cada concurso novo precisa coincidir com a rota oficial individual da Caixa antes
que qualquer alteração seja gravada. Falhas, lacunas, regressões e divergências
interrompem o processo sem modificar o arquivo canônico.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL_FEED = "https://valorfinal.com.br/dados/loterias/lotofacil.csv"
URL_API_CAIXA = "https://servicebus2.caixa.gov.br/portaldeloterias/api/lotofacil"
COLUNAS = ("concurso", "data", "dezenas")
TAMANHO_RESULTADO = 15
TOTAL_DEZENAS = 25
TIMEOUT_SEGUNDOS = 30


class ErroHistorico(ValueError):
    """Dados locais ou obtidos do feed não atendem às regras do histórico."""


class ErroFonte(RuntimeError):
    """Uma fonte remota está indisponível ou não pôde ser interpretada."""


@dataclass(frozen=True)
class Concurso:
    numero: int
    data: date
    dezenas: tuple[int, ...]


@dataclass(frozen=True)
class ResultadoAtualizacao:
    concurso_inicial: int
    concurso_final: int
    concursos_adicionados: int


def _ler_data(valor: str, contexto: str) -> date:
    texto = valor.strip()
    formatos = ("%Y-%m-%d", "%d/%m/%Y")
    for formato in formatos:
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ErroHistorico(f"{contexto}: data inválida {valor!r}; use AAAA-MM-DD.")


def _ler_dezenas(valor: str, contexto: str) -> tuple[int, ...]:
    partes = [parte for parte in re.split(r"[\s;,]+", valor.strip()) if parte]
    try:
        dezenas = tuple(sorted(int(parte) for parte in partes))
    except ValueError as exc:
        raise ErroHistorico(f"{contexto}: lista de dezenas inválida.") from exc
    if len(dezenas) != TAMANHO_RESULTADO or len(set(dezenas)) != TAMANHO_RESULTADO:
        raise ErroHistorico(f"{contexto}: o resultado deve ter 15 dezenas distintas.")
    if any(dezena < 1 or dezena > TOTAL_DEZENAS for dezena in dezenas):
        raise ErroHistorico(f"{contexto}: as dezenas devem estar entre 1 e 25.")
    return dezenas


def validar_sequencia(concursos: list[Concurso] | tuple[Concurso, ...]) -> None:
    """Exige concursos na ordem 1..N, sem duplicatas, lacunas ou datas regressivas."""
    if not concursos:
        raise ErroHistorico("O histórico está vazio.")
    data_anterior: date | None = None
    for esperado, concurso in enumerate(concursos, start=1):
        if concurso.numero != esperado:
            raise ErroHistorico(
                f"Sequência inválida na posição {esperado}: esperado concurso {esperado}, "
                f"recebido {concurso.numero}. Há lacuna, duplicata ou regressão."
            )
        if data_anterior is not None and concurso.data < data_anterior:
            raise ErroHistorico(
                f"Concurso {concurso.numero}: a data retrocede em relação ao concurso anterior."
            )
        if len(concurso.dezenas) != TAMANHO_RESULTADO:
            raise ErroHistorico(f"Concurso {concurso.numero}: são necessárias 15 dezenas.")
        if len(set(concurso.dezenas)) != TAMANHO_RESULTADO:
            raise ErroHistorico(f"Concurso {concurso.numero}: há dezenas duplicadas.")
        if any(dezena < 1 or dezena > TOTAL_DEZENAS for dezena in concurso.dezenas):
            raise ErroHistorico(f"Concurso {concurso.numero}: dezena fora do intervalo 1..25.")
        data_anterior = concurso.data


def parsear_csv(texto: str) -> list[Concurso]:
    """Lê o esquema canônico `concurso;data;dezenas` e valida todos os registros."""
    leitor = csv.DictReader(io.StringIO(texto.lstrip("\ufeff")), delimiter=";")
    if leitor.fieldnames is None:
        raise ErroHistorico("O CSV está vazio ou não contém cabeçalho.")
    if len(leitor.fieldnames) != len(set(leitor.fieldnames)):
        raise ErroHistorico("O CSV contém nomes de coluna duplicados.")
    if set(leitor.fieldnames) != set(COLUNAS):
        raise ErroHistorico(
            "Cabeçalho inesperado; esperado exatamente: " + ";".join(COLUNAS) + "."
        )

    concursos: list[Concurso] = []
    for linha in leitor:
        numero_linha = leitor.line_num
        if None in linha or any(valor is None for valor in linha.values()):
            raise ErroHistorico(f"Linha {numero_linha}: quantidade de colunas inválida.")
        numero_texto = (linha.get("concurso") or "").strip()
        if not re.fullmatch(r"[1-9]\d*", numero_texto):
            raise ErroHistorico(f"Linha {numero_linha}: número de concurso inválido.")
        numero = int(numero_texto)
        data_concurso = _ler_data(linha.get("data") or "", f"Linha {numero_linha}")
        dezenas = _ler_dezenas(
            linha.get("dezenas") or "", f"Linha {numero_linha}, concurso {numero}"
        )
        concursos.append(Concurso(numero, data_concurso, dezenas))
    validar_sequencia(concursos)
    return concursos


def ler_historico(caminho: str | Path) -> list[Concurso]:
    """Lê e valida o histórico local sem alterar o arquivo."""
    arquivo = Path(caminho)
    try:
        texto = arquivo.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ErroHistorico(f"Não foi possível ler {arquivo}: {exc}") from exc
    return parsear_csv(texto)


def serializar_historico(concursos: list[Concurso] | tuple[Concurso, ...]) -> str:
    """Serializa o esquema canônico em formato estável e determinístico."""
    validar_sequencia(concursos)
    saida = io.StringIO(newline="")
    escritor = csv.DictWriter(saida, fieldnames=COLUNAS, delimiter=";", lineterminator="\n")
    escritor.writeheader()
    for concurso in concursos:
        escritor.writerow(
            {
                "concurso": concurso.numero,
                "data": concurso.data.isoformat(),
                "dezenas": " ".join(f"{dezena:02d}" for dezena in concurso.dezenas),
            }
        )
    return saida.getvalue()


def gravar_historico(
    caminho: str | Path, concursos: list[Concurso] | tuple[Concurso, ...]
) -> None:
    """Grava atomicamente somente um histórico já validado."""
    texto = serializar_historico(concursos)
    arquivo = Path(caminho)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=arquivo.parent, delete=False
        ) as stream:
            temporario = stream.name
            stream.write(texto)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporario, arquivo)
    finally:
        if temporario and os.path.exists(temporario):
            os.unlink(temporario)


def baixar_feed() -> str:
    """Obtém o feed CSV com cache revalidado e converte falhas em erro explícito."""
    request = Request(
        URL_FEED,
        headers={
            "Accept": "text/csv,text/plain;q=0.9,*/*;q=0.8",
            "Cache-Control": "no-cache",
            "User-Agent": "lotofacil-lab-historical-validation/1.0",
        },
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SEGUNDOS) as response:
            return response.read().decode("utf-8-sig")
    except (HTTPError, URLError, TimeoutError, UnicodeDecodeError) as exc:
        raise ErroFonte(f"Não foi possível obter o CSV histórico: {exc}") from exc


def buscar_concurso_caixa(numero: int) -> dict[str, object] | None:
    """Consulta um número específico na API Caixa; 400/404 significam ainda ausente."""
    request = Request(
        f"{URL_API_CAIXA}/{numero}",
        headers={
            "Accept": "application/json",
            "Cache-Control": "no-cache",
            "User-Agent": "lotofacil-lab-historical-validation/1.0",
        },
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SEGUNDOS) as response:
            payload = json.loads(response.read().decode("utf-8-sig"))
    except HTTPError as exc:
        if exc.code in {400, 404}:
            return None
        raise ErroFonte(
            f"A API da Caixa respondeu HTTP {exc.code} para o concurso {numero}; "
            "a atualização foi bloqueada."
        ) from exc
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ErroFonte(
            f"Não foi possível consultar o concurso {numero} na API da Caixa: {exc}"
        ) from exc
    if not isinstance(payload, dict):
        raise ErroFonte(f"A API da Caixa retornou JSON inválido para o concurso {numero}.")
    return payload


def parsear_resposta_caixa(payload: dict[str, object], esperado: int) -> Concurso:
    """Valida a resposta individual da Caixa para o número solicitado."""
    try:
        numero_bruto = payload["numero"]
        data_texto = str(payload["dataApuracao"])
        lista = payload["listaDezenas"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ErroFonte(f"Resposta incompleta da Caixa para o concurso {esperado}.") from exc
    if type(numero_bruto) is not int:
        raise ErroFonte(
            f"Número de concurso inválido na resposta da Caixa para {esperado}: "
            "era esperado um inteiro JSON."
        )
    numero = numero_bruto
    if numero != esperado:
        raise ErroFonte(
            f"A Caixa respondeu concurso {numero} ao solicitar {esperado}; atualização bloqueada."
        )
    if not isinstance(lista, list) or any(not isinstance(item, (str, int)) for item in lista):
        raise ErroFonte(f"Lista de dezenas inválida na resposta da Caixa para {esperado}.")
    try:
        data_concurso = _ler_data(data_texto, f"Resposta da Caixa, concurso {esperado}")
        dezenas = _ler_dezenas(
            " ".join(str(item) for item in lista), f"Resposta da Caixa, concurso {esperado}"
        )
    except ErroHistorico as exc:
        raise ErroFonte(str(exc)) from exc
    return Concurso(numero, data_concurso, dezenas)


FeedLoader = Callable[[], str]
CaixaFetcher = Callable[[int], dict[str, object] | None]


def atualizar_historico(
    caminho: str | Path,
    *,
    carregar_feed: FeedLoader = baixar_feed,
    consultar_caixa: CaixaFetcher = buscar_concurso_caixa,
) -> ResultadoAtualizacao:
    """Acrescenta concursos somente após validação total do feed e confirmação Caixa.

    O feed não pode regredir, divergir de dados já persistidos, pular concursos nem
    estar atrás do concurso que a rota individual oficial já disponibiliza. Todos
    os novos registros e uma consulta de avanço são verificados antes da gravação.
    """
    arquivo = Path(caminho)
    if not arquivo.is_file():
        raise ErroHistorico(
            f"Histórico canônico ausente em {arquivo}; não será criado automaticamente."
        )
    local = ler_historico(arquivo)
    remoto = parsear_csv(carregar_feed())
    if len(remoto) < len(local):
        raise ErroHistorico(
            f"Feed desatualizado: vai até {len(remoto)}, mas o histórico local "
            f"vai até {len(local)}."
        )
    if remoto[: len(local)] != local:
        raise ErroHistorico(
            "O feed diverge de concursos já persistidos; nenhuma correção automática foi feita."
        )

    novos = remoto[len(local) :]
    for concurso in novos:
        resposta = consultar_caixa(concurso.numero)
        if resposta is None:
            raise ErroFonte(
                f"A Caixa ainda não confirmou o concurso {concurso.numero}, presente no feed; "
                "nenhuma alteração foi gravada."
            )
        oficial = parsear_resposta_caixa(resposta, concurso.numero)
        if oficial != concurso:
            raise ErroFonte(
                f"Divergência entre o feed e a Caixa no concurso {concurso.numero}; "
                "nenhuma alteração foi gravada."
            )

    numero_avanco = len(remoto) + 1
    resposta_avanco = consultar_caixa(numero_avanco)
    if resposta_avanco is not None:
        parsear_resposta_caixa(resposta_avanco, numero_avanco)
        raise ErroFonte(
            f"A Caixa já disponibiliza o concurso {numero_avanco}, mas o feed vai até "
            f"{len(remoto)}; feed possivelmente desatualizado, sem gravação."
        )

    if novos:
        gravar_historico(arquivo, remoto)
    return ResultadoAtualizacao(
        concurso_inicial=local[0].numero,
        concurso_final=remoto[-1].numero,
        concursos_adicionados=len(novos),
    )


def _registrar_saida_github(resultado: ResultadoAtualizacao) -> None:
    caminho = os.environ.get("GITHUB_OUTPUT")
    if not caminho:
        return
    with Path(caminho).open("a", encoding="utf-8") as saida:
        saida.write(f"new_records={'true' if resultado.concursos_adicionados else 'false'}\n")
        saida.write(f"latest_contest={resultado.concurso_final}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="acao", required=True)
    for acao in ("validar", "atualizar"):
        subparser = subparsers.add_parser(acao)
        subparser.add_argument(
            "--arquivo",
            default="data/historico.csv",
            help="CSV canônico (padrão: data/historico.csv)",
        )
    argumentos = parser.parse_args(argv)
    try:
        if argumentos.acao == "validar":
            concursos = ler_historico(argumentos.arquivo)
            print(
                f"Histórico válido: {len(concursos)} concursos em sequência, "
                f"de 1 a {concursos[-1].numero} (último: {concursos[-1].data.isoformat()})."
            )
            return 0
        resultado = atualizar_historico(argumentos.arquivo)
        _registrar_saida_github(resultado)
        if resultado.concursos_adicionados:
            mensagem = (
                f"Foram acrescentados {resultado.concursos_adicionados} concurso(s) "
                "verificado(s)."
            )
        else:
            mensagem = "Nenhum concurso novo verificado; o histórico não foi alterado."
        print(
            f"{mensagem} Cobertura: 1..{resultado.concurso_final}. "
            "Fonte indisponível, desatualizada ou divergente bloqueia a gravação."
        )
        return 0
    except (ErroHistorico, ErroFonte, OSError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

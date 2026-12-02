import ast
import json
from pathlib import Path

NOTEBOOK_PATH = Path(__file__).parents[1] / "notebooks/kaggle-run/lotofacil_backtest.ipynb"


def carregar_notebook():
    return json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))


def test_notebook_e_json_valido_e_celulas_python_compilam():
    notebook = carregar_notebook()
    assert notebook["nbformat"] == 4
    assert notebook["cells"]

    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert code_cells
    for index, cell in enumerate(code_cells):
        source = "".join(cell["source"])
        ast.parse(source, filename=f"notebook-cell-{index + 1}")


def test_notebook_nao_embute_resultados_ou_matriz_de_exemplo():
    notebook = carregar_notebook()
    notebook_text = "\n".join(
        "".join(cell["source"]) for cell in notebook["cells"]
    )
    assert "data/historico.csv" in notebook_text
    assert "historico_financeiro.csv" in notebook_text
    assert "fechamento.json" in notebook_text
    assert "Não contém concursos de exemplo" in notebook_text
    assert "matriz_posicoes" in notebook_text


def test_notebook_salva_analise_antes_de_backtest_opcional():
    notebook = carregar_notebook()
    code_sources = [
        "".join(cell["source"])
        for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    ]
    analysis_index = next(
        index for index, source in enumerate(code_sources) if "analisar_concursos" in source
    )
    backtest_index = next(
        index for index, source in enumerate(code_sources) if "executar_backtest" in source
    )
    assert analysis_index < backtest_index
    assert "salvar_analise" in code_sources[analysis_index]
    assert "analise_descritiva.json" in code_sources[analysis_index]
    assert "frequencias_dezenas.csv" in code_sources[analysis_index]
    assert "if historico_financeiro_path is not None and config_path is not None" in code_sources[
        backtest_index
    ]

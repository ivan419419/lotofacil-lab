import ast
import json
from pathlib import Path

NOTEBOOK_PATH = Path(__file__).parents[1] / "notebooks/kaggle-run/lotofacil_backtest.ipynb"


def test_kaggle_notebook_is_valid_json_and_python_cells_compile():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    assert notebook["cells"]

    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert code_cells
    for index, cell in enumerate(code_cells):
        source = "".join(cell["source"])
        ast.parse(source, filename=f"notebook-cell-{index + 1}")


def test_notebook_requires_real_user_files_and_never_embeds_example_draws():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    notebook_text = "\n".join(
        "".join(cell["source"]) for cell in notebook["cells"]
    )
    assert "historico.csv" in notebook_text
    assert "fechamento.json" in notebook_text
    assert "Não contém concursos de exemplo" in notebook_text
    assert "matriz_posicoes" in notebook_text

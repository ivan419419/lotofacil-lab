from pathlib import Path

WORKFLOW_PATH = (
    Path(__file__).parents[1] / ".github" / "workflows" / "atualiza-historico.yml"
)


def test_workflow_diaria_tem_execucao_manual_e_permissao_minima_de_escrita():
    content = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert 'cron: "30 2 * * *"' in content
    assert "workflow_dispatch:" in content
    assert "permissions:\n  contents: write" in content
    assert "concurrency:" in content


def test_workflow_so_gera_e_persiste_resumo_quando_ha_concurso_novo():
    content = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "python -m src.historico validar" in content
    assert content.count("python -m src.historico validar --arquivo data/historico.csv") == 2
    assert "python -m src.historico atualizar" in content
    assert content.count("steps.ingest.outputs.new_records == 'true'") == 2
    assert "python -m src.analise_descritiva" in content
    assert content.count("python -m src.analise_descritiva data/historico.csv") == 2
    assert "git add data/historico.csv data/analise_descritiva.json" in content
    assert "git fetch origin main" in content
    assert "git diff --quiet HEAD^..origin/main" in content
    assert "git rebase origin/main" in content
    assert "git push origin HEAD:main" in content
    assert "--force" not in content


def test_workflow_diaria_nao_chama_kaggle_backtest_ou_fechamento():
    content = WORKFLOW_PATH.read_text(encoding="utf-8").lower()
    assert "kaggle" not in content
    assert "backtest" not in content
    assert "fechamentos" not in content

#!/usr/bin/env python3
"""
Script utilitário para geração de PDF de orçamentos técnicos no padrão Solutis Agile.
Utiliza Jinja2 para renderização do template HTML e WeasyPrint para compilação em PDF A4.
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

try:
    import jinja2
    import weasyprint
except ImportError as err:
    print(f"Erro: Dependências ausentes ({err}). Certifique-se de executar com o Python do .venv:")
    print("  /home/pedroglsa/projects/solutis-agile/.venv/bin/python3 generate_budget_pdf.py")
    sys.exit(1)

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_DIR / "templates" / "budget_template.html"

DEFAULT_BUDGET_DATA = {
    "document_title": "Orçamento Técnico - Solutis Agile",
    "badge_title": "Proposta de Orçamento Técnico",
    "title": "Orçamento de Implementação de Software",
    "subtitle": "Construção Completa dos Formulários de Ativos (FO-PAT-02) e Fornecedores/Compras (FO-AD-01)",
    "project_name": "Solutis Agile",
    "issue_date": datetime.now().strftime("%d/%m/%Y"),
    "hp_rate": 15.50,
    "weekly_hours": 24,
    "daily_hours": 4.00,
    "footer_left": "Solutis Agile • Orçamento Técnico dos Formulários de Ativos e Fornecedores",
    "activity_groups": [
        {
            "name": "Banco de Dados (Modelagem Relacional & Migrations)",
            "hours": 24,
            "sub_items": [
                {"name": "Modelagem completa de Ativos (avaliações, matriz de peças, anexos e categorias fiscais VCL)", "days": 3.0},
                {"name": "Modelagem de Compras e Fornecedores (processos de compra, compliance JSONField, TOTVS)", "days": 3.0}
            ]
        },
        {
            "name": "Backend (FastAPI & Django Ninja)",
            "hours": 128,
            "sub_items": [
                {"name": "Módulo de Ativos (CRUD, busca tombo 3 níveis, motor VCL IN RFB 1.700/2017, baixa patrimonial)", "days": 16.0},
                {"name": "Módulo de Compras (processos, mapa CTA, sync CSV de fornecedores, filtros de período)", "days": 16.0}
            ]
        },
        {
            "name": "Frontend (React 19 / Mantine UI)",
            "hours": 112,
            "sub_items": [
                {"name": "Formulário de Ativos (8 seções modulares, matriz dinâmica, painel VCL reativo, painel ESG)", "days": 14.0},
                {"name": "Formulário de Compras (6 abas modulares, mapa cotações CTA, conformidade Tópico 5, PDF)", "days": 14.0}
            ]
        },
        {
            "name": "Correções, Homologação e Testes Automatizados (TDD)",
            "hours": 24,
            "sub_items": [
                {"name": "Homologação técnica, máscara monetária unificada, fusos horários e suítes pytest/vitest", "days": 6.0}
            ]
        }
    ],
    "module_distribution": [
        {"name": "1. Formulário de Avaliação e Descarte de Ativos (FO-PAT-02)", "hours": 144},
        {"name": "2. Formulário de Fornecedores e Análise de Compras (FO-AD-01)", "hours": 144}
    ],
    "scope_boxes": [
        {
            "title": "Módulo de Ativos & Descarte (FO-PAT-02)",
            "items": [
                {"title": "Cálculo Automático do VCL", "description": "Parametrização oficial da IN RFB 1.700/2017 com 7 categorias fiscais, ajuste do último mês e piso residual."},
                {"title": "Busca Inteligente de Ativo", "description": "3 níveis de busca por Tombo/Série (exata, zeros à esquerda e prefixo) com preenchimento de dados de aquisição."},
                {"title": "Matriz de Peças & Sustentabilidade ESG", "description": "Linhas dinâmicas de componentes, % reativo de reuso, economia em R$ e manifesto de transporte MTR."},
                {"title": "Fluxo de Aprovações & Baixa Real", "description": "Suporte a rascunhos, assinaturas de gestor e baixa patrimonial efetiva no sistema (status DESCARTE)."}
            ]
        },
        {
            "title": "Módulo de Fornecedores & Compras (FO-AD-01)",
            "items": [
                {"title": "Conformidade & Evidências (Tópico 5)", "description": "Upload e gestão de 4 documentos comprobatórios essenciais (Solicitação, Autorização, NF e Cotações)."},
                {"title": "Sincronização de Fornecedores", "description": "Carga e seed resiliente via CSV e comando sync_suppliers com suporte à execução offline."},
                {"title": "Mapa Comparativo de Cotações", "description": "Matriz dinâmica com cálculo de CTA (Custo Total de Aquisição) em tempo real e destaque do menor valor."},
                {"title": "Customizações Avançadas", "description": "Múltiplos centros de custo, proteção notranslate em nomes empresariais e visualização formatada para impressão PDF."}
            ]
        }
    ]
}


def compute_budget_totals(data: dict) -> dict:
    """Calcula horas, dias, valores e proporções automaticamente."""
    hp = float(data.get("hp_rate", 16.00))
    daily_h = float(data.get("daily_hours", 4.00))
    weekly_h = float(data.get("weekly_hours", 24))

    total_hours = 0
    for group in data.get("activity_groups", []):
        h = int(group.get("hours", 0))
        group["days"] = round(h / daily_h, 1)
        group["amount"] = round(h * hp, 2)
        total_hours += h

    data["total_hours"] = total_hours
    data["total_days"] = round(total_hours / daily_h, 1)
    data["total_weeks"] = round(total_hours / weekly_h, 1)
    data["total_amount"] = round(total_hours * hp, 2)

    # Distribuição por módulo
    mod_dist = data.get("module_distribution", [])
    if mod_dist:
        for mod in mod_dist:
            mh = int(mod.get("hours", 0))
            mod["days"] = round(mh / daily_h, 1)
            mod["amount"] = round(mh * hp, 2)
            mod["share"] = round((mh / total_hours * 100) if total_hours > 0 else 0, 1)

    return data


def generate_budget_pdf(data: dict, output_path: str, template_path: Path = TEMPLATE_PATH):
    """Renderiza o template HTML via Jinja2 e compila em PDF com WeasyPrint."""
    data = compute_budget_totals(data)

    with open(template_path, "r", encoding="utf-8") as f:
        template_str = f.read()

    template = jinja2.Template(template_str)
    rendered_html = template.render(**data)

    out_file = Path(output_path).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    print(f"Renderizando PDF executivo para: {out_file}")
    html = weasyprint.HTML(string=rendered_html)
    html.write_pdf(str(out_file))

    doc = html.render()
    print(f"Sucesso! PDF gerado com {len(doc.pages)} página(s) ({os.path.getsize(out_file)} bytes).")
    return out_file


def main():
    parser = argparse.ArgumentParser(description="Gerador de PDF de Orçamentos Técnicos - Solutis Agile")
    parser.add_argument("--input-json", "-i", help="Caminho para arquivo JSON com os dados do orçamento")
    parser.add_argument("--output", "-o", default="Orcamento_Solutis_Agile.pdf", help="Caminho do PDF de saída")
    parser.add_argument("--hp", type=float, default=15.50, help="Valor da Hora Pessoa (HP) em R$ (padrão: 15.50)")
    parser.add_argument("--daily-hours", type=float, default=4.00, help="Média de horas trabalhadas por dia útil (padrão: 4.00)")

    args = parser.parse_args()

    if args.input_json and os.path.exists(args.input_json):
        with open(args.input_json, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = DEFAULT_BUDGET_DATA.copy()

    if args.hp:
        data["hp_rate"] = args.hp
    if args.daily_hours:
        data["daily_hours"] = args.daily_hours

    generate_budget_pdf(data, args.output)


if __name__ == "__main__":
    main()

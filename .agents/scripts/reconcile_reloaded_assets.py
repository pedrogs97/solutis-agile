#!/usr/bin/env python3
"""
Script utilitário para diagnóstico e reconciliação de ativos duplicados no Agile
(decorrentes de exclusão e relançamento patrimonial no ERP TOTVS).

Modos de uso:
  python3 reconcile_reloaded_assets.py --all-duplicates --inspect
  python3 reconcile_reloaded_assets.py --all-duplicates --dry-run
  python3 reconcile_reloaded_assets.py --all-duplicates --execute
  python3 reconcile_reloaded_assets.py --tombos 4117 4118 --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

# Garante importação do solutis_manager_back tanto localmente (monorepo) quanto no container (/solutis-agile)
SCRIPT_PATH = Path(__file__).resolve()
REPO_ROOT = SCRIPT_PATH.parent.parent.parent
for candidate in (
    REPO_ROOT / "solutis_manager_back",
    Path("/solutis-agile"),
    Path.cwd(),
):
    if (candidate / "src").is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

# Lista padrão original de tombos (usada apenas se --all-duplicates não for passado)
TARGET_TOMBOS = [
    "4117",
    "4118",
    "4119",
    "4120",
    "4121",
    "4122",
    "4123",
    "4124",
    "4125",
    "4126",
    "4127",
    "4128",
    "4129",
    "4130",
]

PLACEHOLDER_TOMBOS = {
    "",
    "0",
    "-",
    "--",
    "N/A",
    "NA",
    "S/N",
    "SN",
    "SEM TOMBO",
    "SEM REGISTRO",
    "NONE",
    "NULL",
}


def normalize_tombo(value: Optional[str]) -> str:
    """Normaliza o número de tombo (register_number) para comparação exata.

    Remove espaços e zeros à esquerda de valores puramente numéricos.
    Retorna string vazia para valores nulos ou placeholders inválidos.
    """
    if value is None:
        return ""
    cleaned = str(value).strip().upper()
    if cleaned in PLACEHOLDER_TOMBOS:
        return ""
    if cleaned.isdigit():
        stripped = cleaned.lstrip("0")
        if not stripped:
            return ""
        return stripped
    return cleaned


def get_db_session():
    """Obtém sessão do banco de dados do solutis_manager_back."""
    from src.backends import get_db_session as _get_session

    session = _get_session()
    if session is None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from src.config import DATABASE_URL

        engine = create_engine(DATABASE_URL)
        SessionLocal = sessionmaker(bind=engine)
        session = SessionLocal()
    return session


def _import_models():
    """Importa todos os modelos do solutis_manager_back para inicializar mappers e checar FKs."""
    import src.auth.models  # noqa: F401
    import src.document.models  # noqa: F401
    import src.inventory.models  # noqa: F401
    import src.invoice.models  # noqa: F401
    import src.log.models  # noqa: F401
    import src.people.models  # noqa: F401
    import src.term.models  # noqa: F401
    import src.verification.models  # noqa: F401
    from src.asset.models import (
        AssetDisposalModel,
        AssetModel,
        AssetStatusHistoricModel,
    )
    from src.asset_evaluation.models import AssetTechnicalEvaluationModel
    from src.datasync.models import AssetTOTVSModel
    from src.lending.models import LendingModel
    from src.maintenance.models import MaintenanceModel, UpgradeModel

    return {
        "AssetModel": AssetModel,
        "AssetStatusHistoricModel": AssetStatusHistoricModel,
        "AssetDisposalModel": AssetDisposalModel,
        "AssetTechnicalEvaluationModel": AssetTechnicalEvaluationModel,
        "AssetTOTVSModel": AssetTOTVSModel,
        "LendingModel": LendingModel,
        "MaintenanceModel": MaintenanceModel,
        "UpgradeModel": UpgradeModel,
    }


def _collect_asset_relations(session, asset_id: int, models: Dict[str, Any]) -> Dict[str, Any]:
    """Coleta todos os vínculos de chaves estrangeiras de um ativo."""
    LendingModel = models["LendingModel"]
    AssetStatusHistoricModel = models["AssetStatusHistoricModel"]
    AssetDisposalModel = models["AssetDisposalModel"]
    AssetTechnicalEvaluationModel = models["AssetTechnicalEvaluationModel"]
    MaintenanceModel = models["MaintenanceModel"]
    UpgradeModel = models["UpgradeModel"]

    lendings = (
        session.query(LendingModel)
        .filter(LendingModel.asset_id == asset_id)
        .all()
    )
    lending_info = [
        {
            "lending_id": l.id,
            "employee_id": l.employee_id,
            "status_id": l.status_id,
            "deleted": bool(getattr(l, "deleted", False)),
            "created_at": l.created_at.strftime("%Y-%m-%d %H:%M")
            if getattr(l, "created_at", None)
            else None,
        }
        for l in lendings
    ]

    status_history_count = (
        session.query(AssetStatusHistoricModel)
        .filter(AssetStatusHistoricModel.asset_id == asset_id)
        .count()
    )
    maintenance_count = (
        session.query(MaintenanceModel)
        .filter(MaintenanceModel.asset_id == asset_id)
        .count()
    )
    upgrade_count = (
        session.query(UpgradeModel)
        .filter(UpgradeModel.asset_id == asset_id)
        .count()
    )
    disposal_count = (
        session.query(AssetDisposalModel)
        .filter(AssetDisposalModel.asset_id == asset_id)
        .count()
    )
    evaluation_count = (
        session.query(AssetTechnicalEvaluationModel)
        .filter(AssetTechnicalEvaluationModel.asset_id == asset_id)
        .count()
    )

    operational_links_count = (
        len(lending_info)
        + maintenance_count
        + upgrade_count
        + disposal_count
        + evaluation_count
    )

    return {
        "lendings": lending_info,
        "status_history_count": status_history_count,
        "maintenance_count": maintenance_count,
        "upgrade_count": upgrade_count,
        "disposal_count": disposal_count,
        "evaluation_count": evaluation_count,
        "operational_links_count": operational_links_count,
    }


def inspect_assets(
    session=None,
    tombos: Optional[Sequence[str]] = None,
    all_duplicates: bool = False,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, int]]:
    """Inspeciona o banco em modo somente leitura e agrupa ativos por tombo normalizado."""
    models = _import_models()
    AssetModel = models["AssetModel"]
    AssetTOTVSModel = models["AssetTOTVSModel"]

    owns_session = session is None
    if owns_session:
        session = get_db_session()

    stats = {
        "total_assets_scanned": 0,
        "skipped_invalid_tombo": 0,
    }

    try:
        totvs_codes: Set[str] = {
            row[0]
            for row in session.query(AssetTOTVSModel.code).all()
            if row[0] is not None
        }

        target_set: Optional[Set[str]] = None
        if not all_duplicates:
            raw_targets = tombos if tombos is not None else TARGET_TOMBOS
            target_set = {
                norm for t in raw_targets if (norm := normalize_tombo(t))
            }

        all_assets = (
            session.query(AssetModel)
            .order_by(AssetModel.id.asc())
            .all()
        )
        stats["total_assets_scanned"] = len(all_assets)

        grouped_raw: Dict[str, List[Any]] = defaultdict(list)
        for asset in all_assets:
            norm = normalize_tombo(asset.register_number)
            if not norm:
                stats["skipped_invalid_tombo"] += 1
                continue
            if target_set is not None and norm not in target_set:
                continue
            grouped_raw[norm].append(asset)

        results: Dict[str, List[Dict[str, Any]]] = {}
        if target_set is not None:
            for norm in sorted(target_set):
                results[norm] = []

        for norm, asset_list in grouped_raw.items():
            if all_duplicates and len(asset_list) < 2:
                continue

            enriched_list: List[Dict[str, Any]] = []
            for asset in sorted(asset_list, key=lambda a: a.id):
                relations = _collect_asset_relations(session, asset.id, models)
                enriched_list.append(
                    {
                        "id": asset.id,
                        "code": asset.code,
                        "in_assets_totvs": bool(asset.code and asset.code in totvs_codes),
                        "register_number": asset.register_number,
                        "description": asset.description,
                        "serial_number": asset.serial_number,
                        "type_id": asset.type_id,
                        "status_id": asset.status_id,
                        "active": asset.active,
                        "by_agile": asset.by_agile,
                        "value": asset.value,
                        "created_at": asset.created_at.strftime("%Y-%m-%d %H:%M")
                        if asset.created_at
                        else None,
                        "updated_at": asset.updated_at.strftime("%Y-%m-%d %H:%M")
                        if asset.updated_at
                        else None,
                        **relations,
                    }
                )
            results[norm] = enriched_list

        return results, stats
    finally:
        if owns_session:
            session.close()


def _normalize_serial(serial: Optional[str]) -> str:
    if not serial:
        return ""
    cleaned = str(serial).strip().upper()
    if cleaned in PLACEHOLDER_TOMBOS:
        return ""
    return cleaned


def plan_reconciliation(
    grouped_assets: Dict[str, List[Dict[str, Any]]],
    exclude_tombos: Optional[Iterable[str]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Gera o plano de reconciliação separando ações seguras de casos bloqueados."""
    excluded = {
        norm for t in (exclude_tombos or []) if (norm := normalize_tombo(t))
    }

    safe_actions: List[Dict[str, Any]] = []
    blocked_cases: List[Dict[str, Any]] = []

    for tombo, records in sorted(grouped_assets.items()):
        if len(records) < 2:
            continue
        if tombo in excluded:
            blocked_cases.append(
                {
                    "tombo": tombo,
                    "reason": "Excluído explicitamente via --exclude-tombos",
                    "records": records,
                }
            )
            continue

        sorted_recs = sorted(records, key=lambda x: x["id"])

        # Regra 0: Assinatura de relançamento TOTVS — TODOS os registros devem existir
        # em assets_totvs. Registros fora do TOTVS (cadastro manual no Agile, code nulo
        # ou tombo com outro padding) indicam colisão de tombo entre ativos físicos distintos.
        recs_outside_totvs = [r["id"] for r in sorted_recs if not r.get("in_assets_totvs")]
        if recs_outside_totvs:
            blocked_cases.append(
                {
                    "tombo": tombo,
                    "reason": f"Colisão de tombo Agile x TOTVS — registro(s) {recs_outside_totvs} não existem em assets_totvs (não é relançamento TOTVS)",
                    "records": sorted_recs,
                }
            )
            continue

        # Regra 1: Verificar conflito de número de série (sinal de dois ativos físicos distintos)
        distinct_serials = {
            s for r in sorted_recs if (s := _normalize_serial(r.get("serial_number")))
        }
        if len(distinct_serials) > 1:
            blocked_cases.append(
                {
                    "tombo": tombo,
                    "reason": f"Números de série divergentes ({sorted(distinct_serials)}) — possível colisão de tombo entre ativos físicos diferentes",
                    "records": sorted_recs,
                }
            )
            continue

        # Regra 2: Verificar quantos registros possuem vínculos operacionais
        recs_with_links = [
            r for r in sorted_recs if r.get("operational_links_count", 0) > 0
        ]
        if len(recs_with_links) > 1:
            ids_with_links = [r["id"] for r in recs_with_links]
            blocked_cases.append(
                {
                    "tombo": tombo,
                    "reason": f"Múltiplos registros possuem vínculos operacionais (IDs {ids_with_links}) — requer merge manual",
                    "records": sorted_recs,
                }
            )
            continue

        if len(recs_with_links) == 1:
            target_record = recs_with_links[0]
        else:
            # Nenhum tem vínculo operacional: manter o mais antigo (menor ID)
            target_record = sorted_recs[0]

        duplicates_to_remove = [
            r for r in sorted_recs if r["id"] != target_record["id"]
        ]

        # Regra 3: Determinar o código TOTVS oficial (prioriza quem está em assets_totvs)
        recs_in_totvs = [r for r in sorted_recs if r.get("in_assets_totvs")]
        if len(recs_in_totvs) == 1:
            new_totvs_code = recs_in_totvs[0]["code"]
            code_source = f"assets_totvs (ID #{recs_in_totvs[0]['id']})"
        elif len(recs_in_totvs) > 1:
            # Mais de um existe em assets_totvs: pega o mais recente (maior ID)
            latest_in_totvs = recs_in_totvs[-1]
            new_totvs_code = latest_in_totvs["code"]
            code_source = f"mais recente em assets_totvs (ID #{latest_in_totvs['id']})"
        else:
            latest_record = sorted_recs[-1]
            new_totvs_code = latest_record["code"]
            code_source = f"registro mais recente (ID #{latest_record['id']})"

        if not new_totvs_code:
            blocked_cases.append(
                {
                    "tombo": tombo,
                    "reason": "Código TOTVS de destino vazio/nulo — requer revisão manual",
                    "records": sorted_recs,
                }
            )
            continue

        stale_codes = [
            r["code"]
            for r in sorted_recs
            if r["code"] and r["code"] != new_totvs_code
        ]

        safe_actions.append(
            {
                "tombo": tombo,
                "target_id": target_record["id"],
                "old_code": target_record["code"],
                "new_code": new_totvs_code,
                "code_source": code_source,
                "remove_ids": [d["id"] for d in duplicates_to_remove],
                "remove_status_history_total": sum(
                    d.get("status_history_count", 0) for d in duplicates_to_remove
                ),
                "stale_totvs_codes": stale_codes,
                "has_operational_links": target_record.get("operational_links_count", 0) > 0,
            }
        )

    return safe_actions, blocked_cases


def execute_reconciliation(
    safe_actions: List[Dict[str, Any]],
    execute: bool = False,
    session=None,
) -> Dict[str, int]:
    """Executa (ou simula) as ações seguras dentro de uma única transação atômica."""
    models = _import_models()
    AssetModel = models["AssetModel"]
    AssetStatusHistoricModel = models["AssetStatusHistoricModel"]
    AssetTOTVSModel = models["AssetTOTVSModel"]

    owns_session = session is None
    if owns_session:
        session = get_db_session()

    summary = {
        "assets_updated": 0,
        "assets_deleted": 0,
        "status_histories_deleted": 0,
        "assets_totvs_deleted": 0,
        "assets_totvs_updated": 0,
    }

    try:
        for act in safe_actions:
            target_id = act["target_id"]
            new_code = act["new_code"]
            remove_ids = act["remove_ids"]
            stale_codes = act.get("stale_totvs_codes", [])

            if not execute:
                continue

            # 1. Re-validar vínculos operacionais nos duplicados antes de excluir
            for del_id in remove_ids:
                relations = _collect_asset_relations(session, del_id, models)
                if relations["operational_links_count"] > 0:
                    raise RuntimeError(
                        f"Abortado: Ativo duplicado ID #{del_id} (tombo {act['tombo']}) "
                        f"possui {relations['operational_links_count']} vínculo(s) operacional(is)."
                    )

            # 2. Remover histórico de status dos duplicados e excluir duplicados ANTES
            #    de atualizar asset_to_keep.code (evita IntegrityError na constraint UNIQUE)
            for del_id in remove_ids:
                deleted_hist = (
                    session.query(AssetStatusHistoricModel)
                    .filter(AssetStatusHistoricModel.asset_id == del_id)
                    .delete(synchronize_session=False)
                )
                summary["status_histories_deleted"] += deleted_hist

                dup_asset = session.get(AssetModel, del_id)
                if dup_asset is not None:
                    session.delete(dup_asset)
                    summary["assets_deleted"] += 1

            # Flush libera imediatamente os valores de `code` dos duplicados removidos
            session.flush()

            # 3. Atualizar código TOTVS do ativo mantido
            asset_to_keep = session.get(AssetModel, target_id)
            if asset_to_keep is None:
                raise RuntimeError(
                    f"Abortado: Ativo alvo ID #{target_id} (tombo {act['tombo']}) não encontrado."
                )

            if asset_to_keep.code != new_code:
                asset_to_keep.code = new_code
                summary["assets_updated"] += 1
                session.flush()

            # 4. Reconciliar tabela espelho assets_totvs sem violar UNIQUE(code)
            new_code_in_totvs = (
                session.query(AssetTOTVSModel)
                .filter(AssetTOTVSModel.code == new_code)
                .first()
                is not None
            )

            for stale_code in stale_codes:
                stale_row = (
                    session.query(AssetTOTVSModel)
                    .filter(AssetTOTVSModel.code == stale_code)
                    .first()
                )
                if stale_row is None:
                    continue

                if new_code_in_totvs:
                    session.delete(stale_row)
                    summary["assets_totvs_deleted"] += 1
                else:
                    stale_row.code = new_code
                    new_code_in_totvs = True
                    summary["assets_totvs_updated"] += 1
                session.flush()

        if execute:
            session.commit()
        else:
            session.rollback()

        return summary
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


def print_inspection_report(
    grouped_assets: Dict[str, List[Dict[str, Any]]],
    stats: Dict[str, int],
    all_duplicates: bool,
):
    """Imprime relatório estruturado do diagnóstico."""
    print("\n" + "=" * 100)
    scope_label = "TODA A BASE (TODAS AS DUPLICIDADES)" if all_duplicates else "TOMBOS SELECIONADOS"
    print(f"📊 RELATÓRIO DE DIAGNÓSTICO DE ATIVOS E DUPLICIDADES — {scope_label}")
    print("=" * 100)

    duplicates_count = 0
    single_count = 0
    missing_count = 0
    with_links_count = 0

    for tombo, records in sorted(grouped_assets.items()):
        has_links = any(r.get("operational_links_count", 0) > 0 for r in records)
        if has_links:
            with_links_count += 1

        if len(records) > 1:
            status_tag = "⚠️  DUPLICADO"
            duplicates_count += 1
        elif len(records) == 1:
            status_tag = "✅ ÚNICO"
            single_count += 1
        else:
            status_tag = "❌ NÃO ENCONTRADO"
            missing_count += 1

        link_tag = " [COM VÍNCULO]" if has_links else " [SEM VÍNCULO]"
        print(f"\n▶ Tombo: {tombo} ({len(records)} registro(s)) - {status_tag}{link_tag}")

        for idx, rec in enumerate(records, 1):
            lending_summary = (
                ", ".join(
                    [
                        f"Lending #{l['lending_id']}(Colab:{l['employee_id']},St:{l['status_id']},Del:{l['deleted']})"
                        for l in rec["lendings"]
                    ]
                )
                if rec["lendings"]
                else "Nenhum"
            )
            other_links = []
            if rec["maintenance_count"]:
                other_links.append(f"Manut:{rec['maintenance_count']}")
            if rec["upgrade_count"]:
                other_links.append(f"Upgr:{rec['upgrade_count']}")
            if rec["disposal_count"]:
                other_links.append(f"Baixa:{rec['disposal_count']}")
            if rec["evaluation_count"]:
                other_links.append(f"Aval:{rec['evaluation_count']}")
            if rec["status_history_count"]:
                other_links.append(f"HistStatus:{rec['status_history_count']}")
            other_str = " | " + ", ".join(other_links) if other_links else ""
            totvs_flag = "TOTVS:SIM" if rec.get("in_assets_totvs") else "TOTVS:NÃO"

            print(
                f"   [{idx}] ID: {rec['id']:<5} | Code: {str(rec['code']):<12} ({totvs_flag}) | "
                f"Reg: {str(rec['register_number']):<10} | Série: {str(rec['serial_number']):<16} | "
                f"St:{rec['status_id']} | Ativo:{rec['active']} | Criado: {rec['created_at']}"
            )
            print(f"       Comodatos: {lending_summary}{other_str}")
            print(f"       Descrição: {rec['description']}")

    print("\n" + "-" * 100)
    print("📈 RESUMO CONSOLIDADO:")
    print(f"  • Total de ativos varridos na base: {stats.get('total_assets_scanned', 0)}")
    print(f"  • Ignorados (tombo vazio/inválido): {stats.get('skipped_invalid_tombo', 0)}")
    print(f"  • Tombos no relatório: {len(grouped_assets)}")
    print(f"  • Tombos com duplicidade detectada: {duplicates_count}")
    if not all_duplicates:
        print(f"  • Tombos com registro único: {single_count}")
        print(f"  • Tombos não localizados: {missing_count}")
    print(f"  • Tombos com vínculo operacional (comodato/manutenção/etc.): {with_links_count}")
    print("-" * 100)


def print_reconciliation_plan(
    safe_actions: List[Dict[str, Any]],
    blocked_cases: List[Dict[str, Any]],
    execute: bool,
):
    """Exibe o plano de reconciliação detalhado (ações seguras + casos bloqueados)."""
    print("\n" + "=" * 100)
    mode_label = (
        "🚨 EXECUÇÃO REAL (COMMIT)"
        if execute
        else "🧪 SIMULAÇÃO (DRY-RUN - NENHUM DADO SERÁ ALTERADO)"
    )
    print(f"PLANO DE RECONCILIAÇÃO: {mode_label}")
    print("=" * 100)

    print(f"\n✅ AÇÕES SEGURAS PARA RECONCILIAÇÃO AUTOMÁTICA ({len(safe_actions)}):")
    if not safe_actions:
        print("   (Nenhuma ação automática pendente)")
    for act in safe_actions:
        print(f"\n▶ Tombo {act['tombo']}:")
        print(f"   [1] Manter Ativo ID #{act['target_id']} (vínculos: {'SIM' if act['has_operational_links'] else 'NÃO'})")
        print(
            f"   [2] Atualizar Código TOTVS: '{act['old_code']}' ➔ '{act['new_code']}' "
            f"[origem: {act['code_source']}]"
        )
        print(
            f"   [3] Remover duplicado(s) sem vínculo operacional: IDs {act['remove_ids']} "
            f"(+ {act['remove_status_history_total']} linha(s) de asset_status_history)"
        )
        if act["stale_totvs_codes"]:
            print(f"   [4] Limpar/reconciliar código(s) obsoleto(s) em assets_totvs: {act['stale_totvs_codes']}")

    if blocked_cases:
        print(f"\n⛔ CASOS BLOQUEADOS — REQUEREM REVISÃO MANUAL ({len(blocked_cases)}):")
        for case in blocked_cases:
            rec_ids = [r["id"] for r in case["records"]]
            print(f"   • Tombo {case['tombo']} (IDs {rec_ids}): {case['reason']}")

    print("\n" + "-" * 100)
    print(
        f"RESUMO DO PLANO: {len(safe_actions)} tombo(s) seguro(s) | "
        f"{len(blocked_cases)} tombo(s) bloqueado(s) para revisão manual"
    )
    print("-" * 100)


def backup_asset_tables(path: str, session=None) -> Dict[str, int]:
    """Exporta asset, asset_status_history e assets_totvs para JSON antes de alterações."""
    from datetime import datetime as _dt

    models = _import_models()
    owns_session = session is None
    if owns_session:
        session = get_db_session()
    try:
        dump: Dict[str, Any] = {"timestamp": _dt.now().isoformat()}
        counts: Dict[str, int] = {}
        for key, model in (
            ("asset", models["AssetModel"]),
            ("asset_status_history", models["AssetStatusHistoricModel"]),
            ("assets_totvs", models["AssetTOTVSModel"]),
        ):
            cols = [c.name for c in model.__table__.columns]
            rows = [
                dict(zip(cols, r))
                for r in session.execute(model.__table__.select()).all()
            ]
            dump[key] = rows
            counts[key] = len(rows)
        Path(path).write_text(
            json.dumps(dump, ensure_ascii=False, default=str), encoding="utf-8"
        )
        return counts
    finally:
        if owns_session:
            session.close()


def main():
    parser = argparse.ArgumentParser(
        description="Diagnóstico e reconciliação de ativos duplicados no Agile"
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Somente diagnosticar e listar os ativos e vínculos",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simular plano de correção sem alterar o banco",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Executar e comitar a unificação das duplicidades seguras",
    )
    parser.add_argument(
        "--all-duplicates",
        action="store_true",
        help="Detectar todas as duplicidades por register_number na base inteira",
    )
    parser.add_argument(
        "--tombos",
        nargs="*",
        default=None,
        help="Lista customizada de tombos (ignorado se --all-duplicates for usado)",
    )
    parser.add_argument(
        "--exclude-tombos",
        nargs="*",
        default=[],
        help="Lista de tombos a ignorar na reconciliação",
    )
    parser.add_argument(
        "--json-report",
        type=str,
        default=None,
        help="Caminho opcional para exportar o relatório completo em JSON",
    )
    parser.add_argument(
        "--backup-json",
        type=str,
        default=None,
        help="Exporta backup das tabelas afetadas em JSON (obrigatório com --execute)",
    )

    args = parser.parse_args()

    if args.execute and not args.backup_json:
        parser.error("--execute exige --backup-json <caminho> para garantir backup prévio")

    if not args.inspect and not args.dry_run and not args.execute:
        args.inspect = True

    grouped, stats = inspect_assets(
        tombos=args.tombos,
        all_duplicates=args.all_duplicates,
    )

    print_inspection_report(grouped, stats, all_duplicates=args.all_duplicates)

    safe_actions, blocked_cases = plan_reconciliation(
        grouped,
        exclude_tombos=args.exclude_tombos,
    )

    if args.json_report:
        report_payload = {
            "stats": stats,
            "grouped_assets": grouped,
            "safe_actions": safe_actions,
            "blocked_cases": blocked_cases,
        }
        Path(args.json_report).write_text(
            json.dumps(report_payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        print(f"💾 Relatório JSON salvo em: {args.json_report}")

    if args.dry_run:
        print_reconciliation_plan(safe_actions, blocked_cases, execute=False)
        execute_reconciliation(safe_actions, execute=False)
        print("ℹ️  Fim da simulação. Para aplicar as mudanças seguras, execute com --execute")
    elif args.execute:
        print_reconciliation_plan(safe_actions, blocked_cases, execute=True)
        if not safe_actions:
            print("✨ Nenhuma duplicidade segura para executar.")
            return
        counts = backup_asset_tables(args.backup_json)
        print(f"💾 BACKUP_OK em {args.backup_json}: {counts}")
        summary = execute_reconciliation(safe_actions, execute=True)
        print("\n" + "=" * 100)
        print("✅ SUCESSO: Reconciliação concluída e comitada no banco!")
        print(f"   • Ativos atualizados (novo código TOTVS): {summary['assets_updated']}")
        print(f"   • Ativos duplicados removidos: {summary['assets_deleted']}")
        print(f"   • Históricos de status de duplicados removidos: {summary['status_histories_deleted']}")
        print(f"   • Registros obsoletos removidos em assets_totvs: {summary['assets_totvs_deleted']}")
        print(f"   • Registros atualizados em assets_totvs: {summary['assets_totvs_updated']}")
        print("=" * 100)


if __name__ == "__main__":
    main()

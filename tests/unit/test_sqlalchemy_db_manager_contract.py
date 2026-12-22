"""DomainRouter 人格审查/备份方法的调用契约。

这些方法的参数顺序被 legacy 位置调用钉住（persona_updater 以
``(limit, offset, status_filter)`` 位置传参，persona_backup_service 以
``(backup_id, group_id=...)`` 传参）。契约直接断言真实实现的签名，
不再读源码文本——文本比对会把格式变动误报成契约破坏。
"""
from inspect import signature

from astrbot_plugin_self_learning.services.database.sqlalchemy_database_manager import (
    SQLAlchemyDatabaseManager,
)


PERSONA_REVIEW_METHODS = (
    "save_persona_update_record",
    "update_persona_update_record_status",
    "delete_persona_update_record",
    "get_persona_update_record_by_id",
)


def test_persona_review_orm_methods_exist():
    for name in PERSONA_REVIEW_METHODS:
        method = getattr(SQLAlchemyDatabaseManager, name, None)
        assert method is not None, f"缺少 ORM 方法定义: {name}"


def test_reviewed_persona_updates_signature_matches_legacy_call_order():
    params = tuple(
        signature(SQLAlchemyDatabaseManager.get_reviewed_persona_update_records).parameters
    )
    assert params == ("self", "limit", "offset", "status_filter"), (
        "签名顺序必须兼容 legacy 调用: "
        f"get_reviewed_persona_update_records(limit, offset, status_filter)，实际 {params}"
    )


def test_persona_backup_management_signatures_match_legacy_call_order():
    expected_params_by_method = {
        "get_persona_backups": ("self", "group_id", "limit", "include_content"),
        "get_persona_backup": ("self", "backup_id", "group_id"),
        "restore_persona_backup": ("self", "group_id", "backup_id"),
        "delete_persona_backup": ("self", "backup_id", "group_id"),
    }

    for method_name, expected_params in expected_params_by_method.items():
        method = getattr(SQLAlchemyDatabaseManager, method_name, None)
        assert method is not None, f"缺少人格备份管理 ORM 方法定义: {method_name}"

        param_names = tuple(signature(method).parameters.keys())
        assert param_names[:len(expected_params)] == expected_params, (
            f"人格备份管理方法 `{method_name}` 的参数签名与 legacy 调用不兼容；"
            f"期望前 {len(expected_params)} 个参数为 {expected_params}，实际为 {param_names}"
        )

"""调查计数回执领域服务：现场班组手机登记/补报的物种群点计数。
回执同步后进入复访核验候选；补报保留班组、人员与观测地点。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

COUNT_FIELDS = ("观测数量", "北岸数量", "南岸数量")


class CountReceiptService(BaseModuleService):
    MODULE = "count_receipt"
    ENTITY = "计数回执"
    OPERATION_TERM = "登记回执"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "回执编号", "物种名称", "调查区域", "观测地点", "班组", "观测人员",
        "观测数量", "北岸数量", "南岸数量", "观测开始", "观测结束", "补报说明",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = [
        "物种名称", "调查区域", "观测地点", "班组", "观测人员",
        "观测数量", "观测开始", "观测结束",
    ]
    STATUS_ORDER = ["已登记", "已同步", "待复核", "已核验", "已入账", "已作废"]
    ACTION_RULES = {"同步回执": "已同步", "撤回回执": "已作废"}
    NEGATIVE_ACTIONS = ["撤回回执"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        for field in COUNT_FIELDS:
            raw = values.get(field)
            if raw in (None, ""):
                values[field] = 0
                continue
            try:
                values[field] = int(raw)
            except (TypeError, ValueError):
                return None, [f"{field}须为整数"]
        if not str(values.get("补报说明") or "").strip():
            values["补报说明"] = "原始登记"
        entry, missing = super()._create_entry(values)
        if entry is not None and not str(entry.get("回执编号") or "").strip():
            code = f"RCPT-{entry['id']:04d}"
            entry["回执编号"] = code
            if not str(entry.get("登记编号") or "").strip():
                entry["登记编号"] = code
        return entry, missing

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """同步动作落库后，在事务外做同群候选检测，避免嵌套写事务。"""
        entry, message = super().run_action(entry_id, action)
        if entry is not None and action == "同步回执":
            from app.services.revisit_verify import RevisitVerifyService
            created = RevisitVerifyService().detect_candidates()
            if created:
                message += f"，检测到同群候选，已生成核验单：{'、'.join(created)}"
        return entry, message

"""复访领取领域服务：下一班次凭本底调查记录领取复访区域。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class RevisitClaimService(BaseModuleService):
    MODULE = "revisit_claim"
    ENTITY = "领取单"
    OPERATION_TERM = "领取区域"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "领取单号", "复访区域", "关联调查", "领取班次", "领取人", "复访目标",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["复访区域", "领取班次", "领取人"]
    STATUS_ORDER = ["待领取", "已领取", "复访中", "已办结", "已撤回"]
    ACTION_RULES = {"领取区域": "已领取", "开始复访": "复访中", "办结复访": "已办结", "取消领取": "已撤回"}
    NEGATIVE_ACTIONS = ["取消领取"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super()._run_action(entry_id, action)
        # 办结与取消都是终态，不再计入待处理
        if entry is not None and action in ("办结复访", "取消领取"):
            entry["pending"] = False
        return entry, message

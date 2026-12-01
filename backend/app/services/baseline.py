"""本底调查领域服务：凭调查计数回执办理本次计数，支持溯源与复访领取。
入账只计核验单确认数量，待核差额留在现场复访，不把两份申报加总。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.services.revisit_verify import receipt_ids_of
from app.store import store


class BaselineService(BaseModuleService):
    MODULE = "baseline"
    ENTITY = "调查记录"
    OPERATION_TERM = "登记调查"
    ACTION_HOLD = None
    LIST_FIELDS = ["调查区域", "调查方法", "调查人员", "调查日期", "本次计数", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["调查区域", "调查方法", "调查人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记调查": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is not None:
            try:
                entry["本次计数"] = int(entry.get("本次计数") or 0)
            except (TypeError, ValueError):
                entry["本次计数"] = 0
        return entry, missing

    # ── 凭调查计数回执办理本次计数 ────────────────────────────

    def settle_count(
        self,
        baseline_id: int,
        verify_id: int,
        operator: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """把核验单的确认数量计入本底调查；待核差额不入账，转复访核验。"""
        baseline = store.find(self.MODULE, baseline_id)
        if baseline is None:
            return None, f"调查记录 {baseline_id} 不存在或已归档"
        if baseline.get("status") != "已确认":
            return None, "本底调查未确认，不能办理本次计数"
        verify = store.find("revisit_verify", verify_id)
        if verify is None:
            return None, f"核验单 {verify_id} 不存在或已归档"
        if verify.get("_settled_into"):
            return None, f"该核验单已入账到 {verify['_settled_into']}，不能重复办理"
        if verify.get("status") not in ("核验中", "已核验"):
            return None, f"核验单当前为「{verify.get('status')}」，完成核对后才能入账"
        confirmed = int(verify.get("确认数量") or 0)
        if confirmed <= 0:
            return None, "确认数量为 0，没有可入账的群点数"
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        disputed = int(verify.get("待核差额") or 0)
        receipt_ids = receipt_ids_of(verify)

        # 1) 本底调查入账：只入确认数量，逐笔记账留溯源
        with store.edit(self.MODULE):
            row = store.find(self.MODULE, baseline_id)
            row["本次计数"] = int(row.get("本次计数") or 0) + confirmed
            ledger = row.setdefault("_count_ledger", [])
            ledger.append({
                "数量": confirmed,
                "来源核验单": verify.get("核验单号"),
                "涉及回执": verify.get("涉及回执"),
                "待核差额": disputed,
                "经办人": operator.strip() or verify.get("负责人") or "",
                "入账时间": now,
            })

        # 2) 核验单 → 已入账；仍有待核差额时保持待办，转复访
        with store.edit("revisit_verify"):
            row = store.find("revisit_verify", verify_id)
            row["status"] = "已入账"
            row["_settled_into"] = baseline.get("登记编号")
            row["pending"] = disputed > 0
            if disputed > 0:
                note = f"待核差额{disputed}只未计入本轮，转复访核验"
                if note not in str(row.get("备注说明", "")):
                    row["备注说明"] = f"{row.get('备注说明', '')}；{note}".strip("；")

        # 3) 涉及回执 → 已入账
        with store.edit("count_receipt"):
            for receipt_id in receipt_ids:
                receipt = store.find("count_receipt", receipt_id)
                if receipt is not None:
                    receipt["status"] = "已入账"
                    receipt["pending"] = False

        # 4) 溯源关联：调查 ← 核验单 ← 回执
        store.link_ref("baseline", baseline_id, "revisit_verify", verify_id, "settle_verify")
        for receipt_id in receipt_ids:
            store.link_ref("baseline", baseline_id, "count_receipt", receipt_id, "count_from")

        message = f"已凭调查计数回执办理本次计数：入账{confirmed}只（来源{verify.get('核验单号')}）"
        if disputed > 0:
            message += f"，待核差额{disputed}只未计入，转复访核验"
        return store.find(self.MODULE, baseline_id), message

    # ── 溯源：回查每个数来自哪条观测 ──────────────────────────

    def trace_counts(self, baseline_id: int) -> dict[str, Any] | None:
        baseline = store.find(self.MODULE, baseline_id)
        if baseline is None:
            return None
        verifies = []
        for ref in store.get_refs_from(self.MODULE, baseline_id, "settle_verify"):
            verify = store.find("revisit_verify", ref["target_id"])
            if verify is None:
                continue
            receipts = []
            for receipt_id in receipt_ids_of(verify):
                receipt = store.find("count_receipt", receipt_id)
                if receipt is not None:
                    receipts.append(receipt)
            verifies.append({"核验单": verify, "来源回执": receipts})
        return {
            "调查记录": baseline,
            "本次计数": baseline.get("本次计数", 0),
            "入账明细": baseline.get("_count_ledger", []),
            "核验溯源": verifies,
        }

    # ── 下一班次领取复访区域 ──────────────────────────────────

    def claim_revisit(
        self,
        baseline_id: int,
        shift: str,
        claimant: str,
        area: str = "",
        target: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        baseline = store.find(self.MODULE, baseline_id)
        if baseline is None:
            return None, f"调查记录 {baseline_id} 不存在或已归档"
        if baseline.get("status") != "已确认":
            return None, "本底调查未确认，下一班不能领取复访区域"
        if not shift.strip() or not claimant.strip():
            return None, "领取班次与领取人不能为空"
        with store.edit("revisit_claim"):
            rows = store.rows("revisit_claim")
            new_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            code = f"CLM-{new_id:04d}"
            claim = {
                "id": new_id, "status": "待领取", "pending": True, "abnormal": False,
                "领取单号": code,
                "复访区域": area.strip() or baseline.get("调查区域", ""),
                "关联调查": baseline.get("登记编号", ""),
                "领取班次": shift.strip(),
                "领取人": claimant.strip(),
                "复访目标": target.strip() or "核验待核差额",
                "登记编号": code,
                "负责人": claimant.strip(),
                "生效版本": "v1.0",
                "备注说明": f"凭本底调查 {baseline.get('登记编号', '')} 领取",
            }
            rows.append(claim)
        store.link_ref("baseline", baseline_id, "revisit_claim", new_id, "revisit_claim")
        return claim, f"已登记复访领取 {code}，下一班可凭单复访"

    def revisit_claims(self, baseline_id: int) -> list[dict[str, Any]]:
        """本底调查关联的复访领取单。"""
        claims = []
        for ref in store.get_refs_from(self.MODULE, baseline_id, "revisit_claim"):
            claim = store.find("revisit_claim", ref["target_id"])
            if claim is not None:
                claims.append(claim)
        return claims

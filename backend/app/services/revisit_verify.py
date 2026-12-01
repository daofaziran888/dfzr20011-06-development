"""复访核验领域服务：同一物种、调查范围内且观测时间重叠的回执候选，核对为同一群。
隔日观测时间不相交，不能抵扣本轮；待核差额在核验完成前不得加总入账。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


def _overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """观测时间重叠判定：两段区间有交集。隔日不重叠，不能抵扣。"""
    return (
        str(a.get("观测开始", "")) < str(b.get("观测结束", ""))
        and str(b.get("观测开始", "")) < str(a.get("观测结束", ""))
    )


def _same_group(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """同群候选判定：同一物种、同一调查范围、观测时间重叠。"""
    return (
        a.get("物种名称") == b.get("物种名称")
        and a.get("调查区域") == b.get("调查区域")
        and _overlap(a, b)
    )


def _cluster_by_overlap(receipts: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """按观测时间重叠把回执聚成簇（连通分量，A∩B、B∩C 则 ABC 同簇）。"""
    clusters: list[list[dict[str, Any]]] = []
    for receipt in receipts:
        for cluster in clusters:
            if any(_overlap(receipt, other) for other in cluster):
                cluster.append(receipt)
                break
        else:
            clusters.append([receipt])
    merged = True
    while merged:
        merged = False
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                if any(_overlap(a, b) for a in clusters[i] for b in clusters[j]):
                    clusters[i].extend(clusters.pop(j))
                    merged = True
                    break
            if merged:
                break
    return clusters


def receipt_ids_of(verify: dict[str, Any]) -> list[int]:
    """核验单涉及的回执 id：cross_refs 与内部字段合并，兼容种子数据。"""
    ids = [
        ref["target_id"]
        for ref in store.get_refs_from("revisit_verify", verify["id"], "verify_receipt")
    ]
    for raw in verify.get("_receipt_ids", []):
        if raw not in ids:
            ids.append(raw)
    return ids


class RevisitVerifyService(BaseModuleService):
    MODULE = "revisit_verify"
    ENTITY = "核验单"
    OPERATION_TERM = "开始核验"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "核验单号", "核验区域", "物种名称", "涉及回执", "涉及班组",
        "申报合计", "确认数量", "待核差额", "核验结论",
        "登记编号", "负责人", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["核验区域", "物种名称"]
    STATUS_ORDER = ["待核验", "核验中", "已核验", "已入账"]
    ACTION_RULES = {"开始核验": "核验中", "完成核验": "已核验", "退回现场": "待核验"}
    NEGATIVE_ACTIONS = ["退回现场"]

    # ── 同群候选检测 ─────────────────────────────────────────

    def detect_candidates(self) -> list[str]:
        """扫描已同步回执，按同群规则聚簇，为多回执冲突簇生成核验单。"""
        receipts = [r for r in store.rows("count_receipt") if r.get("status") == "已同步"]
        groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for receipt in receipts:
            key = (receipt.get("物种名称"), receipt.get("调查区域"))
            groups.setdefault(key, []).append(receipt)
        created: list[str] = []
        for (species, area), rows in groups.items():
            for cluster in _cluster_by_overlap(rows):
                if len(cluster) < 2:
                    continue
                code = self._ensure_verify(species, area, cluster)
                if code:
                    created.append(code)
        return created

    def _ensure_verify(self, species: str, area: str, cluster: list[dict[str, Any]]) -> str | None:
        """为一簇候选回执建核验单；任一成员已在核验单中则跳过（幂等）。"""
        ids = sorted(int(c["id"]) for c in cluster)
        for existing in store.rows(self.MODULE):
            if set(ids) & set(receipt_ids_of(existing)):
                return None
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            new_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            code = f"VER-{new_id:04d}"
            total = sum(int(c.get("观测数量") or 0) for c in cluster)
            teams = "、".join(sorted({str(c.get("班组", "")) for c in cluster}))
            receipt_codes = "、".join(str(c.get("回执编号", c["id"])) for c in cluster)
            rows.append({
                "id": new_id, "status": "待核验", "pending": True, "abnormal": False,
                "核验单号": code, "核验区域": area, "物种名称": species,
                "涉及回执": receipt_codes, "涉及班组": teams,
                "申报合计": total, "确认数量": 0, "待核差额": 0,
                "核验结论": "待现场核对",
                "登记编号": code, "负责人": "", "生效版本": "v1.0",
                "备注说明": "系统按同群规则自动检测生成，申报合计为未核验加和，不得直接入账",
                "_receipt_ids": ids,
            })
        with store.edit("count_receipt"):
            for receipt_id in ids:
                receipt = store.find("count_receipt", receipt_id)
                if receipt is not None and receipt.get("status") == "已同步":
                    receipt["status"] = "待复核"
        for receipt_id in ids:
            store.link_ref("revisit_verify", new_id, "count_receipt", receipt_id, "verify_receipt")
        return code

    # ── 现场核对：登记确认数量与待核差额 ──────────────────────

    def reconcile(
        self,
        verify_id: int,
        confirmed: Any,
        disputed: Any,
        conclusion: str = "",
        operator: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """登记核对结果：确认数量可入账，待核差额留在现场待复访，不加总。"""
        with store.edit(self.MODULE):
            verify = store.find(self.MODULE, verify_id)
            if verify is None:
                return None, f"核验单 {verify_id} 不存在或已归档"
            if verify.get("status") not in ("待核验", "核验中"):
                return None, f"核验单当前为「{verify.get('status')}」，不能登记核对结果"
            try:
                confirmed = int(confirmed)
                disputed = int(disputed)
            except (TypeError, ValueError):
                return None, "确认数量与待核差额须为整数"
            if confirmed < 0 or disputed < 0:
                return None, "确认数量与待核差额不能为负"
            total = int(verify.get("申报合计") or 0)
            if confirmed > total or disputed > total:
                return None, "确认数量或待核差额不能超过申报合计"
            verify["确认数量"] = confirmed
            verify["待核差额"] = disputed
            if conclusion.strip():
                verify["核验结论"] = conclusion.strip()
            if operator.strip():
                verify["负责人"] = operator.strip()
            verify["status"] = "核验中"
            verify["pending"] = True
            return verify, (
                f"已登记核对结果：确认{confirmed}只、待核差额{disputed}只；"
                "待核部分不计入本轮计数，两份申报不得直接加总"
            )

    # ── 待核项查询：调查范围、同群判定、纳入本轮计数的条件 ────

    def verify_criteria(self, verify_id: int) -> dict[str, Any] | None:
        verify = store.find(self.MODULE, verify_id)
        if verify is None:
            return None
        receipts = []
        for receipt_id in receipt_ids_of(verify):
            receipt = store.find("count_receipt", receipt_id)
            if receipt is not None:
                receipts.append(receipt)
        return {
            "核验单": verify,
            "调查范围": verify.get("核验区域"),
            "同群判定": {
                "判定规则": ["同一物种", "同一调查范围", "观测时间重叠"],
                "说明": "隔日观测时间不相交，不能抵扣本轮；仅下列候选回执可核对为同一群",
                "候选回执": [
                    {
                        "回执编号": r.get("回执编号"),
                        "班组": r.get("班组"),
                        "观测人员": r.get("观测人员"),
                        "观测地点": r.get("观测地点"),
                        "观测数量": r.get("观测数量"),
                        "北岸数量": r.get("北岸数量"),
                        "南岸数量": r.get("南岸数量"),
                        "观测开始": r.get("观测开始"),
                        "观测结束": r.get("观测结束"),
                    }
                    for r in receipts
                ],
            },
            "纳入本轮计数条件": [
                "核验单完成核对（状态为核验中或已核验）",
                "确认数量大于 0",
                "本底调查记录已确认",
                "仅确认数量入账，待核差额不计入本轮计数",
            ],
            "当前核对": {
                "申报合计": verify.get("申报合计"),
                "确认数量": verify.get("确认数量"),
                "待核差额": verify.get("待核差额"),
                "状态": verify.get("status"),
            },
        }

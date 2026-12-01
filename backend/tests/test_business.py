"""业务测试：覆盖巡护→采样→事件→整改全链路，以及离线同步逻辑。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def fresh_store():
    """创建独立测试 Store 实例"""
    db_path = tempfile.mktemp(suffix=f"_{unittest.TestCase.id.__name__}.sqlite3")
    db_file = Path(db_path)
    db_file.unlink(missing_ok=True)
    os.environ["WORKBENCH_DB"] = db_path

    # 重载 store 单例
    import app.store as sm
    sm.store.path = Path(db_path)
    sm.store.__init__()
    return sm.store


def teardown_store():
    """清理测试数据库"""
    db_path = os.environ.get("WORKBENCH_DB", "")
    if db_path:
        Path(db_path).unlink(missing_ok=True)


from app.store import store
from app.services.patrol_route import PatrolRouteService
from app.services.water_sample import WaterSampleService
from app.services.species import SpeciesService
from app.services.pollution import PollutionService
from app.services.photo import PhotoService
from app.services.marker import MarkerService
from app.services.report import ReportService
from app.services.offline_sync import OfflineSyncService
from app.services.baseline import BaselineService
from app.services.count_receipt import CountReceiptService
from app.services.revisit_verify import RevisitVerifyService


class TestPatrolToDispatchChain(unittest.TestCase):
    """测试：巡护路线发布→自动生成任务单"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_patrol.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.patrol = PatrolRouteService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_01_patrol_route_has_5_seeds(self):
        """巡护路线应有5条种子数据"""
        rows = store.rows("patrol_route")
        self.assertEqual(len(rows), 5)

    def test_02_publish_route_generates_dispatch(self):
        """发布路线时自动生成任务派发单"""
        before = len(store.rows("dispatch"))
        with store.edit("patrol_route"):
            for r in store.rows("patrol_route"):
                if r["id"] == 3:
                    r["status"] = "待确认"
        entry, msg = self.patrol.run_action(3, "发布路线")
        self.assertIsNotNone(entry)
        self.assertIn("已自动生成任务派发单", msg)
        after = len(store.rows("dispatch"))
        self.assertGreater(after, before)

    def test_03_route_detail_includes_related_data(self):
        """路线详情包含关联的水样、物种和界桩途经点"""
        detail = self.patrol.get_route_detail(1)
        self.assertIsNotNone(detail)
        self.assertIn("route", detail)
        self.assertIn("samples", detail)
        self.assertIn("species", detail)
        self.assertIn("waypoints", detail)


class TestWaterSampleSpeciesChain(unittest.TestCase):
    """测试：水质采样关联巡护路线，物种观察关联同一路线"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_water.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.water = WaterSampleService()
        cls.species = SpeciesService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_04_create_sample_linked_to_route(self):
        """创建水质采样并关联巡护路线"""
        values = {
            "采样点": "测试采样点A", "pH值": "7.0", "溶解氧": "6.0mg/L",
            "浊度值": "10NTU", "登记编号": "WATE-T001",
            "负责人": "测试员", "生效版本": "v1.0", "备注说明": "测试关联",
        }
        entry, missing = self.water.create_with_route(values, route_id=1)
        self.assertIsNotNone(entry)
        self.assertEqual(missing, [])
        route_samples = store.get_route_samples(1)
        self.assertTrue(any(s["id"] == entry["id"] for s in route_samples))

    def test_05_create_species_linked_to_same_route(self):
        """同一巡护路线创建物种观察"""
        values = {
            "物种名称": "测试鱼类", "个体数量": 5, "观察生境": "浅水区",
            "行为描述": "游动", "登记编号": "SPEC-T001",
            "负责人": "测试员", "生效版本": "v1.0", "备注说明": "测试",
        }
        entry, missing = self.species.create_with_route(values, route_id=1)
        self.assertIsNotNone(entry)
        self.assertEqual(missing, [])
        route_species = store.get_route_species(1)
        self.assertGreaterEqual(len(route_species), 1)


class TestPollutionRectifyChain(unittest.TestCase):
    """测试：污染事件→整改督办→简报汇总"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_pollution.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.pollution = PollutionService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_06_report_pollution_creates_rectify(self):
        """上报污染事件时自动生成整改督办单"""
        with store.edit("pollution"):
            for r in store.rows("pollution"):
                if r["id"] == 3:
                    r["status"] = "待确认"
        before_rectify = len(store.rows("rectify"))
        entry, msg = self.pollution.run_action(3, "上报事件")
        self.assertIsNotNone(entry)
        self.assertIn("已自动生成整改督办单", msg)
        after_rectify = len(store.rows("rectify"))
        self.assertGreater(after_rectify, before_rectify)

    def test_07_pollution_has_rectifications(self):
        """确认污染事件关联的整改单"""
        rectifications = self.pollution.get_rectifications(1)
        self.assertIsInstance(rectifications, list)

    def test_08_generate_report_from_pollutions(self):
        """从污染事件和整改数据生成月度简报"""
        report_svc = ReportService()
        entry, missing = report_svc.generate_from_pollutions(
            "2026年10月", "淮河入河口", "王河长"
        )
        self.assertIsNotNone(entry)
        self.assertEqual(missing, [])
        self.assertIn("10月", entry["简报周期"])


class TestPhotoLinkage(unittest.TestCase):
    """测试：现场影像绑定到采样和岸线记录"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_photo.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.photo = PhotoService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_09_link_photo_to_sample(self):
        """影像绑定到水质采样记录"""
        result = self.photo.link_to_sample(1, 1)
        self.assertTrue(result)
        photos = store.get_sample_photos(1)
        self.assertTrue(any(p["id"] == 1 for p in photos))

    def test_10_link_photo_to_bankline(self):
        """影像绑定到岸线变化记录"""
        result = self.photo.link_to_bankline(2, 2)
        self.assertTrue(result)


class TestMarkerWaypoint(unittest.TestCase):
    """测试：界桩作为巡护路线途经点"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_marker.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.marker = MarkerService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_11_add_marker_as_waypoint(self):
        """界桩添加为巡护路线途经点"""
        result = self.marker.add_to_route(1, 1)
        self.assertTrue(result)
        waypoints = store.get_route_waypoints(1)
        self.assertTrue(any(w["id"] == 1 for w in waypoints))

    def test_12_add_marker_to_route_fails_for_nonexistent(self):
        """不存在的界桩添加失败"""
        result = self.marker.add_to_route(999, 1)
        self.assertFalse(result)


class TestOfflineSync(unittest.TestCase):
    """测试：离线同步批量回传"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_sync.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.sync = OfflineSyncService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_13_receive_offline_sample_batch(self):
        """接收离线批量水质采样数据"""
        before = len(store.rows("water_sample"))
        batch = [
            {
                "_module": "water_sample", "_route_id": 1,
                "采样点": "离线采样点1", "pH值": "7.1", "溶解氧": "5.8mg/L",
                "浊度值": "15NTU", "登记编号": "WATE-O1",
                "负责人": "离线端", "生效版本": "v1.0", "备注说明": "离线回传",
            },
            {
                "_module": "water_sample", "_route_id": 1,
                "采样点": "离线采样点2", "pH值": "6.9", "溶解氧": "4.5mg/L",
                "浊度值": "22NTU", "登记编号": "WATE-O2",
                "负责人": "离线端", "生效版本": "v1.0", "备注说明": "离线回传",
            },
        ]
        result = self.sync.receive_offline_batch(batch)
        self.assertEqual(result["received"], 2)
        self.assertEqual(result["synced"], 2)
        self.assertEqual(result["failed"], 0)
        after = len(store.rows("water_sample"))
        self.assertEqual(after, before + 2)

    def test_14_offline_sync_with_invalid_module(self):
        """离线同步未知模块应报错"""
        batch = [{"_module": "nonexistent_module", "field": "value"}]
        result = self.sync.receive_offline_batch(batch)
        self.assertEqual(result["synced"], 0)
        self.assertEqual(result["failed"], 1)

    def test_15_offline_sync_records_log(self):
        """离线同步后生成同步日志"""
        before = len(store.rows("offline_sync"))
        batch = [{
            "_module": "weather",
            "观测时间": "2026-11-28", "气温": "15°C",
            "风速": "3级", "降雨量": "0mm",
            "登记编号": "WEAT-O1", "负责人": "离线端",
            "生效版本": "v1.0", "备注说明": "离线回传",
        }]
        self.sync.receive_offline_batch(batch)
        after = len(store.rows("offline_sync"))
        self.assertGreater(after, before)

    def test_16_offline_sync_species_with_route(self):
        """离线同步物种观察并关联巡护路线"""
        batch = [{
            "_module": "species", "_route_id": 2,
            "物种名称": "测试候鸟", "个体数量": 12,
            "观察生境": "湿地", "行为描述": "迁徙停歇",
            "登记编号": "SPEC-O1", "负责人": "离线端",
            "生效版本": "v1.0", "备注说明": "离线回传",
        }]
        result = self.sync.receive_offline_batch(batch)
        self.assertEqual(result["synced"], 1)
        route_species = store.get_route_species(2)
        self.assertGreater(len(route_species), 0)


class TestRevisitVerifyChain(unittest.TestCase):
    """复访核验全链路：回执同步→同群候选→核对→入账→溯源→复访领取。"""

    @classmethod
    def setUpClass(cls):
        cls._db_path = tempfile.mktemp(suffix="_revisit.sqlite3")
        Path(cls._db_path).unlink(missing_ok=True)
        os.environ["WORKBENCH_DB"] = cls._db_path
        import app.store as sm
        sm.store.path = Path(cls._db_path)
        sm.store.__init__()
        cls.receipt = CountReceiptService()
        cls.verify = RevisitVerifyService()
        cls.baseline = BaselineService()

    @classmethod
    def tearDownClass(cls):
        Path(cls._db_path).unlink(missing_ok=True)

    def test_01_seed_receipts_and_verify_ready(self):
        """种子：甲乙两组各报12只的回执与核验单就绪"""
        receipts = store.rows("count_receipt")
        self.assertEqual(len(receipts), 4)
        verify = store.find("revisit_verify", 1)
        self.assertIsNotNone(verify)
        self.assertEqual(verify["申报合计"], 24)
        self.assertEqual(verify["确认数量"], 8)
        self.assertEqual(verify["待核差额"], 4)

    def test_02_sync_detects_same_group_candidates(self):
        """同物种+同调查范围+时间重叠的回执同步后自动生成核验单"""
        values_a = {
            "物种名称": "夜鹭", "调查区域": "龙子湖南岸", "观测地点": "南岸湾区",
            "班组": "甲组", "观测人员": "李监测", "观测数量": 6,
            "北岸数量": 6, "南岸数量": 0,
            "观测开始": "2026-11-28 14:00", "观测结束": "2026-11-28 15:00",
        }
        values_b = {
            "物种名称": "夜鹭", "调查区域": "龙子湖南岸", "观测地点": "南岸湾区",
            "班组": "乙组", "观测人员": "王巡护", "观测数量": 6,
            "北岸数量": 6, "南岸数量": 0,
            "观测开始": "2026-11-28 14:30", "观测结束": "2026-11-28 15:30",
        }
        entry_a, _ = self.receipt.create_entry(values_a)
        entry_b, _ = self.receipt.create_entry(values_b)
        before = len(store.rows("revisit_verify"))
        _, msg_a = self.receipt.run_action(entry_a["id"], "同步回执")
        # 只有一条已同步，不成簇，不生成核验单
        self.assertEqual(len(store.rows("revisit_verify")), before)
        _, msg_b = self.receipt.run_action(entry_b["id"], "同步回执")
        self.assertIn("已生成核验单", msg_b)
        self.assertEqual(len(store.rows("revisit_verify")), before + 1)
        # 两条回执进入待复核
        self.assertEqual(store.find("count_receipt", entry_a["id"])["status"], "待复核")
        self.assertEqual(store.find("count_receipt", entry_b["id"])["status"], "待复核")

    def test_03_other_day_receipt_not_clustered(self):
        """隔日回执时间不重叠，不能抵扣本轮，不进入同一核验单"""
        values = {
            "物种名称": "夜鹭", "调查区域": "龙子湖南岸", "观测地点": "南岸湾区",
            "班组": "丙组", "观测人员": "赵巡护", "观测数量": 6,
            "北岸数量": 6, "南岸数量": 0,
            "观测开始": "2026-11-27 14:00", "观测结束": "2026-11-27 15:00",
        }
        entry, _ = self.receipt.create_entry(values)
        before = len(store.rows("revisit_verify"))
        _, msg = self.receipt.run_action(entry["id"], "同步回执")
        self.assertNotIn("已生成核验单", msg)
        self.assertEqual(len(store.rows("revisit_verify")), before)
        # 隔日回执保持已同步，未被拉入核验
        self.assertEqual(store.find("count_receipt", entry["id"])["status"], "已同步")

    def test_04_reconcile_registers_confirmed_and_disputed(self):
        """现场核对：登记确认数量与待核差额"""
        verify_id = len(store.rows("revisit_verify"))  # test_02 生成的核验单
        entry, msg = self.verify.reconcile(
            verify_id, confirmed=6, disputed=0,
            conclusion="两组均拍到同一群6只", operator="李监测",
        )
        self.assertIsNotNone(entry)
        self.assertEqual(entry["确认数量"], 6)
        self.assertEqual(entry["status"], "核验中")

    def test_05_settle_only_confirmed_never_24(self):
        """关键：入账只计确认数量8，不把两份各12加成24"""
        entry, msg = self.baseline.settle_count(4, 1, operator="李监测")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["本次计数"], 8)
        self.assertNotEqual(entry["本次计数"], 24)
        # 核验单与回执都已入账
        self.assertEqual(store.find("revisit_verify", 1)["status"], "已入账")
        self.assertEqual(store.find("count_receipt", 1)["status"], "已入账")
        self.assertEqual(store.find("count_receipt", 2)["status"], "已入账")

    def test_06_pending_disputed_keeps_verify_pending(self):
        """待核差额>0：核验单入账后仍待办，现场端能处理待核差额"""
        verify = store.find("revisit_verify", 1)
        self.assertEqual(verify["待核差额"], 4)
        self.assertTrue(verify["pending"])
        self.assertIn("转复访", verify["备注说明"])

    def test_07_settle_is_idempotent(self):
        """同一核验单不能重复入账"""
        entry, msg = self.baseline.settle_count(4, 1)
        self.assertIsNone(entry)
        self.assertIn("不能重复办理", msg)
        self.assertEqual(store.find("baseline", 4)["本次计数"], 8)

    def test_08_trace_counts_to_source_receipts(self):
        """已完成的调查能回查每个数来自哪条观测"""
        trace = self.baseline.trace_counts(4)
        self.assertIsNotNone(trace)
        self.assertEqual(trace["本次计数"], 8)
        self.assertEqual(len(trace["入账明细"]), 1)
        self.assertEqual(trace["入账明细"][0]["数量"], 8)
        self.assertEqual(trace["入账明细"][0]["来源核验单"], "VER-0001")
        verifies = trace["核验溯源"]
        self.assertEqual(len(verifies), 1)
        receipt_codes = {r["回执编号"] for r in verifies[0]["来源回执"]}
        self.assertEqual(receipt_codes, {"RCPT-0001", "RCPT-0002"})

    def test_09_supplement_keeps_team_and_location(self):
        """补报保留人员和地点，两组各自记录可分别检查"""
        values = {
            "物种名称": "白鹭", "调查区域": "淠河中游浅滩", "观测地点": "堤脚浅滩南汊",
            "班组": "乙组", "观测人员": "王巡护", "观测数量": 3,
            "北岸数量": 0, "南岸数量": 3,
            "观测开始": "2026-11-28 10:00", "观测结束": "2026-11-28 10:20",
            "补报说明": "补报",
        }
        entry, missing = self.receipt.create_entry(values)
        self.assertEqual(missing, [])
        self.assertEqual(entry["班组"], "乙组")
        self.assertEqual(entry["观测人员"], "王巡护")
        self.assertEqual(entry["观测地点"], "堤脚浅滩南汊")
        self.assertEqual(entry["补报说明"], "补报")
        # 两组各自记录仍可分别检索
        team_a = [r for r in store.rows("count_receipt") if r.get("班组") == "甲组"]
        team_b = [r for r in store.rows("count_receipt") if r.get("班组") == "乙组"]
        self.assertGreaterEqual(len(team_a), 1)
        self.assertGreaterEqual(len(team_b), 2)

    def test_10_claim_revisit_area_for_next_shift(self):
        """下一班凭本底调查领取复访区域"""
        claim, msg = self.baseline.claim_revisit(
            4, shift="2026-11-29 早班", claimant="张巡护",
            area="淠河中游浅滩南区", target="核验向南4只是否同群",
        )
        self.assertIsNotNone(claim)
        self.assertEqual(claim["status"], "待领取")
        self.assertEqual(claim["关联调查"], "BASE-0004")
        claims = self.baseline.revisit_claims(4)
        self.assertTrue(any(c["id"] == claim["id"] for c in claims))

    def test_11_criteria_shows_scope_rules_and_conditions(self):
        """待核期间可查：调查范围、同群判定、纳入本轮计数的条件"""
        criteria = self.verify.verify_criteria(1)
        self.assertIsNotNone(criteria)
        self.assertEqual(criteria["调查范围"], "淠河中游浅滩")
        rules = criteria["同群判定"]["判定规则"]
        self.assertIn("同一物种", rules)
        self.assertIn("观测时间重叠", rules)
        conditions = criteria["纳入本轮计数条件"]
        self.assertTrue(any("待核差额不计入" in c for c in conditions))
        candidates = criteria["同群判定"]["候选回执"]
        self.assertEqual(len(candidates), 2)

    def test_12_unconfirmed_baseline_cannot_settle_or_claim(self):
        """本底调查未确认：不能办理计数，也不能领取复访"""
        entry, msg = self.baseline.settle_count(3, 1)
        self.assertIsNone(entry)
        self.assertIn("未确认", msg)
        claim, msg = self.baseline.claim_revisit(3, "2026-11-29 早班", "张巡护")
        self.assertIsNone(claim)
        self.assertIn("未确认", msg)


if __name__ == "__main__":
    unittest.main()
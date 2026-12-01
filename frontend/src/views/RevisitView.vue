<template>
  <section class="page revisit-page">
    <header class="page-head">
      <div>
        <h2>复访核验工作台</h2>
        <p class="page-desc">
          手机登记物种群地点数后，在此核验群点数：同一物种、调查范围内且观测时间重叠的候选才能核对为同一群，
          待核差额不加总，本底调查凭调查计数回执办理本次计数。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" type="button" data-testid="open-receipt" @click="openReceipt()">登记/补报回执</button>
        <button class="btn" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <ol class="flow-bar">
      <li>回执同步</li><li>同群候选</li><li>现场核对</li><li>凭回执入账</li><li>复访领取</li>
    </ol>

    <div class="stat-row">
      <article class="stat-card"><span class="stat-label">计数回执</span><strong class="stat-value">{{ receipts.length }}</strong></article>
      <article class="stat-card"><span class="stat-label">待核核验单</span><strong class="stat-value">{{ pendingVerifies.length }}</strong></article>
      <article class="stat-card warn"><span class="stat-label">待核差额合计</span><strong class="stat-value">{{ totalDisputed }}</strong></article>
      <article class="stat-card ok"><span class="stat-label">已入账计数</span><strong class="stat-value">{{ totalSettled }}</strong></article>
    </div>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>

    <!-- ① 调查计数回执 -->
    <section class="panel">
      <h3>① 调查计数回执 <small>现场登记/补报，同步后进入同群候选</small></h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>回执编号</th><th>物种</th><th>调查区域</th><th>观测地点</th><th>班组/人员</th>
            <th>数量(北/南)</th><th>观测时间</th><th>补报</th><th>状态</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in receipts" :key="row.id">
            <td>{{ row.回执编号 }}</td>
            <td>{{ row.物种名称 }}</td>
            <td>{{ row.调查区域 }}</td>
            <td>{{ row.观测地点 }}</td>
            <td>{{ row.班组 }}·{{ row.观测人员 }}</td>
            <td>{{ row.观测数量 }}（北{{ row.北岸数量 }}/南{{ row.南岸数量 }}）</td>
            <td>{{ row.观测开始 }}~{{ shortTime(row.观测结束) }}</td>
            <td>{{ row.补报说明 }}</td>
            <td><span class="tag" :data-status="row.status">{{ row.status }}</span></td>
            <td class="row-actions">
              <button v-if="row.status === '已登记'" class="link" type="button" @click="syncReceipt(row)">同步回执</button>
              <span v-else class="muted">—</span>
            </td>
          </tr>
          <tr v-if="!receipts.length"><td colspan="10" class="empty-state">暂无回执，先登记/补报</td></tr>
        </tbody>
      </table></div>
    </section>

    <!-- ② 复访核验单 -->
    <section class="panel">
      <h3>② 复访核验单 <small>申报合计为未核验加和，仅确认数量可入账，待核差额留现场复访</small></h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>核验单号</th><th>物种</th><th>核验区域</th><th>涉及回执/班组</th>
            <th>申报合计</th><th>确认数量</th><th>待核差额</th><th>状态</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in verifies" :key="row.id" :class="{ 'row-warn': Number(row.待核差额) > 0 && row.status !== '已入账' }">
            <td>{{ row.核验单号 }}</td>
            <td>{{ row.物种名称 }}</td>
            <td>{{ row.核验区域 }}</td>
            <td>{{ row.涉及回执 }}<br /><span class="muted">{{ row.涉及班组 }}</span></td>
            <td><span class="tag unverified" title="未核验加和，不得直接入账">{{ row.申报合计 }}</span></td>
            <td><strong class="ok-text">{{ row.确认数量 }}</strong></td>
            <td><strong :class="Number(row.待核差额) > 0 ? 'warn-text' : ''">{{ row.待核差额 }}</strong></td>
            <td><span class="tag" :data-status="row.status">{{ row.status }}</span></td>
            <td class="row-actions">
              <button v-if="['待核验','核验中'].includes(String(row.status))" class="link" type="button" @click="openReconcile(row)">核对</button>
              <button v-if="['核验中','已核验'].includes(String(row.status)) && Number(row.确认数量) > 0" class="link" type="button" @click="openSettle(row)">办理入账</button>
              <button class="link" type="button" @click="showCriteria(row)">判定</button>
            </td>
          </tr>
          <tr v-if="!verifies.length"><td colspan="9" class="empty-state">暂无核验单，同步同群回执后自动生成</td></tr>
        </tbody>
      </table></div>
    </section>

    <!-- 判定面板：调查范围、同群判定、纳入条件 -->
    <section v-if="criteria" class="panel criteria-panel">
      <h3>同群判定与纳入条件 <small>{{ criteria.核验单.核验单号 }}（待核差额 {{ criteria.当前核对.待核差额 }} 只待复访）</small>
        <button class="link close" type="button" @click="criteria = null">收起</button>
      </h3>
      <div class="criteria-grid">
        <div>
          <h4>调查范围</h4>
          <p>{{ criteria.调查范围 }}</p>
          <h4>同群判定规则</h4>
          <ul><li v-for="r in criteria.同群判定.判定规则" :key="r">{{ r }}</li></ul>
          <p class="muted">{{ criteria.同群判定.说明 }}</p>
        </div>
        <div>
          <h4>候选回执（可核对为同一群）</h4>
          <ul>
            <li v-for="c in criteria.同群判定.候选回执" :key="String(c.回执编号)">
              {{ c.回执编号 }}｜{{ c.班组 }}·{{ c.观测人员 }}｜{{ c.观测地点 }}｜{{ c.观测数量 }}只｜{{ c.观测开始 }}~{{ shortTime(c.观测结束) }}
            </li>
          </ul>
          <h4>纳入本轮计数的条件</h4>
          <ul><li v-for="c in criteria.纳入本轮计数条件" :key="c">{{ c }}</li></ul>
        </div>
      </div>
    </section>

    <!-- ③ 本底调查：入账、溯源、领取复访 -->
    <section class="panel">
      <h3>③ 本底调查 <small>凭调查计数回执办理本次计数，可回查每个数来自哪条观测</small></h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>登记编号</th><th>调查区域</th><th>调查方法</th><th>调查人员</th><th>本次计数</th><th>状态</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in baselines" :key="row.id">
            <td>{{ row.登记编号 }}</td>
            <td>{{ row.调查区域 }}</td>
            <td>{{ row.调查方法 }}</td>
            <td>{{ row.调查人员 }}</td>
            <td><strong class="ok-text">{{ row.本次计数 ?? 0 }}</strong></td>
            <td><span class="tag" :data-status="row.status">{{ row.status }}</span></td>
            <td class="row-actions">
              <button class="link" type="button" @click="showTrace(row)">溯源</button>
              <button v-if="row.status === '已确认'" class="link" type="button" @click="openClaim(row)">领取复访</button>
            </td>
          </tr>
          <tr v-if="!baselines.length"><td colspan="7" class="empty-state">暂无本底调查</td></tr>
        </tbody>
      </table></div>
    </section>

    <!-- 溯源面板 -->
    <section v-if="trace" class="panel trace-panel">
      <h3>计数溯源 <small>{{ trace.调查记录.登记编号 }}｜本次计数 {{ trace.本次计数 }} 只</small>
        <button class="link close" type="button" @click="trace = null">收起</button>
      </h3>
      <div v-if="trace.入账明细.length">
        <div v-for="(item, i) in trace.入账明细" :key="i" class="trace-item">
          <p><strong>{{ item.数量 }} 只</strong> 入账于 {{ item.入账时间 }}（经办 {{ item.经办人 || '—' }}），来源核验单 {{ item.来源核验单 }}，待核差额 {{ item.待核差额 }} 只未计入</p>
        </div>
        <div v-for="v in trace.核验溯源" :key="v.核验单.id" class="trace-source">
          <h4>核验单 {{ v.核验单.核验单号 }} 的来源观测</h4>
          <ul>
            <li v-for="r in v.来源回执" :key="r.id">
              {{ r.回执编号 }}｜{{ r.班组 }}·{{ r.观测人员 }}｜{{ r.观测地点 }}｜{{ r.观测数量 }}只（北{{ r.北岸数量 }}/南{{ r.南岸数量 }}）｜{{ r.观测开始 }}~{{ shortTime(r.观测结束) }}
            </li>
          </ul>
        </div>
      </div>
      <p v-else class="muted">该调查尚未凭回执入账，暂无计数来源。</p>
    </section>

    <!-- 登记/补报回执 模态 -->
    <div v-if="showReceipt" class="modal-backdrop">
      <form class="modal" @submit.prevent="submitReceipt">
        <h3>登记/补报计数回执</h3>
        <div class="field-grid">
          <label class="create-field"><span>物种名称 *</span><input v-model="receiptForm.物种名称" required /></label>
          <label class="create-field"><span>调查区域 *</span><input v-model="receiptForm.调查区域" required /></label>
          <label class="create-field"><span>观测地点 *</span><input v-model="receiptForm.观测地点" required /></label>
          <label class="create-field"><span>班组 *</span><input v-model="receiptForm.班组" required placeholder="甲组/乙组" /></label>
          <label class="create-field"><span>观测人员 *</span><input v-model="receiptForm.观测人员" required /></label>
          <label class="create-field"><span>观测数量 *</span><input v-model="receiptForm.观测数量" required type="number" min="0" /></label>
          <label class="create-field"><span>北岸数量</span><input v-model="receiptForm.北岸数量" type="number" min="0" /></label>
          <label class="create-field"><span>南岸数量</span><input v-model="receiptForm.南岸数量" type="number" min="0" /></label>
          <label class="create-field"><span>观测开始 *</span><input v-model="receiptForm.观测开始" required placeholder="2026-11-28 08:00" /></label>
          <label class="create-field"><span>观测结束 *</span><input v-model="receiptForm.观测结束" required placeholder="2026-11-28 09:30" /></label>
          <label class="create-field"><span>补报说明</span>
            <select v-model="receiptForm.补报说明"><option>原始登记</option><option>补报</option></select>
          </label>
        </div>
        <div class="page-actions">
          <button class="btn" type="button" @click="showReceipt = false">取消</button>
          <button class="btn primary" type="submit" :disabled="busy">{{ busy ? '提交中…' : '确认登记' }}</button>
        </div>
      </form>
    </div>

    <!-- 核对 模态 -->
    <div v-if="reconcileTarget" class="modal-backdrop">
      <form class="modal" @submit.prevent="submitReconcile">
        <h3>现场核对 {{ reconcileTarget.核验单号 }}</h3>
        <p class="muted">
          申报合计 {{ reconcileTarget.申报合计 }} 只为未核验加和。请登记两组一致确认的数量与仍有争议的待核差额，
          待核差额不计入本轮计数。
        </p>
        <label class="create-field"><span>确认数量（两组一致，如堤脚往北 8 只）</span><input v-model.number="reconcileForm.confirmed" type="number" min="0" required /></label>
        <label class="create-field"><span>待核差额（争议待复访，如向南 4 只）</span><input v-model.number="reconcileForm.disputed" type="number" min="0" required /></label>
        <label class="create-field"><span>核验结论</span><input v-model="reconcileForm.conclusion" placeholder="北区8只两组一致；南区4只待复访" /></label>
        <label class="create-field"><span>核对人</span><input v-model="reconcileForm.operator" /></label>
        <div class="page-actions">
          <button class="btn" type="button" @click="reconcileTarget = null">取消</button>
          <button class="btn primary" type="submit" :disabled="busy">登记核对结果</button>
        </div>
      </form>
    </div>

    <!-- 入账 模态 -->
    <div v-if="settleTarget" class="modal-backdrop">
      <form class="modal" @submit.prevent="submitSettle">
        <h3>凭回执办理入账 {{ settleTarget.核验单号 }}</h3>
        <p class="muted">
          将把确认数量 <strong class="ok-text">{{ settleTarget.确认数量 }}</strong> 只计入所选本底调查；
          待核差额 <strong class="warn-text">{{ settleTarget.待核差额 }}</strong> 只不入账，转复访核验。
        </p>
        <label class="create-field"><span>本底调查 *</span>
          <select v-model.number="settleForm.baselineId" required>
            <option :value="0" disabled>选择已确认的调查</option>
            <option v-for="b in confirmedBaselines" :key="b.id" :value="b.id">{{ b.登记编号 }}｜{{ b.调查区域 }}</option>
          </select>
        </label>
        <label class="create-field"><span>经办人</span><input v-model="settleForm.operator" /></label>
        <div class="page-actions">
          <button class="btn" type="button" @click="settleTarget = null">取消</button>
          <button class="btn primary" type="submit" :disabled="busy">办理入账</button>
        </div>
      </form>
    </div>

    <!-- 领取复访 模态 -->
    <div v-if="claimTarget" class="modal-backdrop">
      <form class="modal" @submit.prevent="submitClaim">
        <h3>领取复访区域 <small>{{ claimTarget.登记编号 }}</small></h3>
        <label class="create-field"><span>领取班次 *</span><input v-model="claimForm.shift" required placeholder="2026-11-29 早班" /></label>
        <label class="create-field"><span>领取人 *</span><input v-model="claimForm.claimant" required /></label>
        <label class="create-field"><span>复访区域</span><input v-model="claimForm.area" :placeholder="String(claimTarget.调查区域 || '')" /></label>
        <label class="create-field"><span>复访目标</span><input v-model="claimForm.target" placeholder="核验向南4只是否同群" /></label>
        <div class="page-actions">
          <button class="btn" type="button" @click="claimTarget = null">取消</button>
          <button class="btn primary" type="submit" :disabled="busy">登记领取</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  claimRevisit,
  createEntry,
  fetchBaselineTrace,
  fetchVerifyCriteria,
  listEntries,
  reconcileVerify,
  runAction,
  settleVerify,
} from '@/api/backend-service'
import type { BaselineTrace, EntryRow, VerifyCriteria } from '@/data/types'

const receipts = ref<EntryRow[]>([])
const verifies = ref<EntryRow[]>([])
const baselines = ref<EntryRow[]>([])
const errorMessage = ref('')
const busy = ref(false)

const showReceipt = ref(false)
const reconcileTarget = ref<EntryRow | null>(null)
const settleTarget = ref<EntryRow | null>(null)
const claimTarget = ref<EntryRow | null>(null)
const criteria = ref<VerifyCriteria | null>(null)
const trace = ref<BaselineTrace | null>(null)

const emptyReceipt = () => ({
  物种名称: '', 调查区域: '', 观测地点: '', 班组: '', 观测人员: '',
  观测数量: '', 北岸数量: '', 南岸数量: '', 观测开始: '', 观测结束: '', 补报说明: '原始登记',
})
const receiptForm = ref<Record<string, string>>(emptyReceipt())
const reconcileForm = ref({ confirmed: 0, disputed: 0, conclusion: '', operator: '' })
const settleForm = ref({ baselineId: 0, operator: '' })
const claimForm = ref({ shift: '', claimant: '', area: '', target: '' })

const pendingVerifies = computed(() => verifies.value.filter((v) => ['待核验', '核验中'].includes(String(v.status))))
const totalDisputed = computed(() => verifies.value.reduce((sum, v) => sum + (Number(v.待核差额) || 0), 0))
const totalSettled = computed(() => baselines.value.reduce((sum, b) => sum + (Number(b.本次计数) || 0), 0))
const confirmedBaselines = computed(() => baselines.value.filter((b) => b.status === '已确认'))

function shortTime(value: unknown): string {
  return String(value ?? '').slice(5)
}

async function reload() {
  errorMessage.value = ''
  try {
    const [rc, vf, bl] = await Promise.all([
      listEntries('count_receipt'),
      listEntries('revisit_verify'),
      listEntries('baseline'),
    ])
    receipts.value = rc.items
    verifies.value = vf.items
    baselines.value = bl.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '数据读取失败'
  }
}

function openReceipt() {
  receiptForm.value = emptyReceipt()
  showReceipt.value = true
}

async function submitReceipt() {
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry('count_receipt', receiptForm.value)
    if (!result.ok) throw new Error(result.message)
    showReceipt.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    busy.value = false
  }
}

async function syncReceipt(row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await runAction('count_receipt', Number(row.id), '同步回执')
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '同步失败'
  }
}

function openReconcile(row: EntryRow) {
  reconcileTarget.value = row
  reconcileForm.value = {
    confirmed: Number(row.确认数量) || 0,
    disputed: Number(row.待核差额) || 0,
    conclusion: String(row.核验结论 ?? ''),
    operator: '',
  }
}

async function submitReconcile() {
  if (!reconcileTarget.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await reconcileVerify(Number(reconcileTarget.value.id), reconcileForm.value)
    if (!result.ok) throw new Error(result.message)
    reconcileTarget.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '核对失败'
  } finally {
    busy.value = false
  }
}

function openSettle(row: EntryRow) {
  settleTarget.value = row
  settleForm.value = { baselineId: confirmedBaselines.value[0]?.id ?? 0, operator: '' }
}

async function submitSettle() {
  if (!settleTarget.value || !settleForm.value.baselineId) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await settleVerify(settleForm.value.baselineId, Number(settleTarget.value.id), settleForm.value.operator)
    if (!result.ok) throw new Error(result.message)
    settleTarget.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '入账失败'
  } finally {
    busy.value = false
  }
}

async function showCriteria(row: EntryRow) {
  errorMessage.value = ''
  try {
    criteria.value = await fetchVerifyCriteria(Number(row.id))
    trace.value = null
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '判定读取失败'
  }
}

async function showTrace(row: EntryRow) {
  errorMessage.value = ''
  try {
    trace.value = await fetchBaselineTrace(Number(row.id))
    criteria.value = null
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '溯源读取失败'
  }
}

function openClaim(row: EntryRow) {
  claimTarget.value = row
  claimForm.value = { shift: '', claimant: '', area: String(row.调查区域 ?? ''), target: '' }
}

async function submitClaim() {
  if (!claimTarget.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await claimRevisit(Number(claimTarget.value.id), claimForm.value)
    if (!result.ok) throw new Error(result.message)
    claimTarget.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领取失败'
  } finally {
    busy.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.revisit-page .panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 16px;
}
.revisit-page .panel h3 {
  margin: 0 0 10px;
  font-size: 16px;
}
.revisit-page .panel h3 small {
  color: var(--muted);
  font-weight: 400;
  font-size: 12px;
  margin-left: 8px;
}
.revisit-page .panel h4 {
  margin: 10px 0 4px;
  font-size: 13px;
}
.revisit-page .panel ul {
  margin: 4px 0;
  padding-left: 18px;
  font-size: 13px;
}
.flow-bar {
  display: flex;
  gap: 8px;
  list-style: none;
  padding: 0;
  margin: 0 0 14px;
  flex-wrap: wrap;
}
.flow-bar li {
  background: #e6ede7;
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 4px 14px;
  font-size: 12px;
  color: #344e40;
}
.flow-bar li + li::before {
  content: '→';
  margin-right: 8px;
  color: var(--muted);
}
.tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 12px;
  background: #eef2f6;
  white-space: nowrap;
}
.tag[data-status='已入账'],
.tag[data-status='已确认'],
.tag[data-status='已办结'] {
  background: #dcf3e3;
  color: #1c6b34;
}
.tag[data-status='待复核'],
.tag[data-status='核验中'],
.tag[data-status='待核验'] {
  background: #fdeccd;
  color: #92580a;
}
.tag.unverified {
  background: #fde2e2;
  color: #a3231b;
}
.row-warn {
  background: #fffaf0;
}
.ok-text { color: #1c6b34; }
.warn-text { color: #b4530a; }
.muted { color: var(--muted); font-size: 12px; }
.stat-card.warn { border-top-color: #d97706; }
.stat-card.ok { border-top-color: #1c6b34; }
.close { float: right; }
.criteria-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
@media (max-width: 720px) {
  .criteria-grid { grid-template-columns: 1fr; }
}
.trace-item {
  border-left: 3px solid #1c6b34;
  padding: 4px 12px;
  margin-bottom: 8px;
  background: #f4f9f5;
}
.trace-source {
  margin-top: 10px;
}
.field-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 14px;
}
@media (max-width: 720px) {
  .field-grid { grid-template-columns: 1fr; }
}
.create-field select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
}
</style>

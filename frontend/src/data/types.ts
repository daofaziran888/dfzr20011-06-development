/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 复访核验：待核项的同群判定与纳入条件。 */
export type VerifyCriteria = {
  核验单: EntryRow
  调查范围: string
  同群判定: {
    判定规则: string[]
    说明: string
    候选回执: Record<string, string | number>[]
  }
  纳入本轮计数条件: string[]
  当前核对: { 申报合计: number; 确认数量: number; 待核差额: number; 状态: string }
}

/** 本底调查计数溯源：每个数来自哪条观测。 */
export type BaselineTrace = {
  调查记录: EntryRow
  本次计数: number
  入账明细: Record<string, string | number>[]
  核验溯源: { 核验单: EntryRow; 来源回执: EntryRow[] }[]
}

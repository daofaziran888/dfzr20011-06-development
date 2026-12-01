import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, BaselineTrace, EntryRow, OverviewResult, PageResult, VerifyCriteria } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ── 复访核验 ─────────────────────────────────────────────

export async function reconcileVerify(
  verifyId: number,
  payload: { confirmed: number; disputed: number; conclusion?: string; operator?: string },
): Promise<ActionResult> {
  const query = new URLSearchParams({
    confirmed: String(payload.confirmed),
    disputed: String(payload.disputed),
    conclusion: payload.conclusion ?? '',
    operator: payload.operator ?? '',
  })
  const response = await request(`/api/cross/verify/${verifyId}/reconcile?${query}`, { method: 'POST' })
  return await response.json()
}

export async function settleVerify(
  baselineId: number,
  verifyId: number,
  operator = '',
): Promise<ActionResult> {
  const query = new URLSearchParams({ verify_id: String(verifyId), operator })
  const response = await request(`/api/cross/baseline/${baselineId}/settle?${query}`, { method: 'POST' })
  return await response.json()
}

export async function fetchVerifyCriteria(verifyId: number): Promise<VerifyCriteria> {
  const response = await request(`/api/cross/verify/${verifyId}/criteria`)
  if (!response.ok) throw new Error('核验判定读取失败')
  return await response.json()
}

export async function fetchBaselineTrace(baselineId: number): Promise<BaselineTrace> {
  const response = await request(`/api/cross/baseline/${baselineId}/trace`)
  if (!response.ok) throw new Error('计数溯源读取失败')
  return await response.json()
}

export async function claimRevisit(
  baselineId: number,
  payload: { shift: string; claimant: string; area?: string; target?: string },
): Promise<ActionResult> {
  const query = new URLSearchParams({
    shift: payload.shift,
    claimant: payload.claimant,
    area: payload.area ?? '',
    target: payload.target ?? '',
  })
  const response = await request(`/api/cross/baseline/${baselineId}/claim-revisit?${query}`, { method: 'POST' })
  return await response.json()
}

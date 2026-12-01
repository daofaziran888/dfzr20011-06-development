import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import RevisitView from '@/views/RevisitView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 复访核验工作台是专用视图，必须先于通用模块动态路由注册。
    { path: '/revisit', name: 'revisit', component: RevisitView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router

import { createRouter, createWebHistory } from 'vue-router'
import { loadSession, state } from './state'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    { path: '/login', name: 'login', component: () => import('./views/LoginView.vue'), meta: { public: true } },
    { path: '/', name: 'overview', component: () => import('./views/OverviewView.vue') },
    { path: '/sammanfattning/:year?', name: 'recap', component: () => import('./views/RecapView.vue') },
    { path: '/kvitton', name: 'receipts', component: () => import('./views/ReceiptsView.vue') },
    { path: '/kvitton/:id', name: 'receipt', component: () => import('./views/ReceiptView.vue') },
    { path: '/produkter', name: 'products', component: () => import('./views/ProductsView.vue') },
    { path: '/produkter/kategorier', name: 'categories', component: () => import('./views/CategoriesView.vue') },
    { path: '/produkter/granska', name: 'categorize', component: () => import('./views/CategorizeView.vue') },
    { path: '/produkter/:id', name: 'product', component: () => import('./views/ProductView.vue') },
    { path: '/importera', name: 'import', component: () => import('./views/ImportView.vue') },
    { path: '/installningar', name: 'settings', component: () => import('./views/SettingsView.vue') },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  if (!state.loaded) await loadSession()
  if (!to.meta.public && !state.user) {
    return { name: 'login', query: to.fullPath !== '/' ? { next: to.fullPath } : {} }
  }
  if (to.name === 'login' && state.user) return { name: 'overview' }
})

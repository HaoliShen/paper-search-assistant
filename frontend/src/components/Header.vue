<script setup lang="ts">
import {computed} from 'vue'
import {ElMessage} from 'element-plus'
import {Expand, Fold, SwitchButton, User} from '@element-plus/icons-vue'
import {useRoute, useRouter} from 'vue-router'
import {useUserstore} from '@/store/user'

const props = defineProps<{
  sidebarCollapsed?: boolean
}>()

const emit = defineEmits<{
  (event: 'toggle-sidebar'): void
}>()

const router = useRouter()
const route = useRoute()
const userStore = useUserstore()

const pageTitle = computed(() => {
  if (route.path.startsWith('/index/library')) return '论文库'
  if (route.path.startsWith('/index/users')) return '用户管理'
  if (route.path.startsWith('/index/addUser')) return '添加用户'
  return '论文搜索助手'
})

async function logout() {
  userStore.clearAuth()
  ElMessage.success('已退出')
  await router.push('/')
}
</script>

<template>
  <header class="app-header">
    <div class="header-left">
      <el-button
          class="icon-button"
          :icon="props.sidebarCollapsed ? Expand : Fold"
          text
          @click="emit('toggle-sidebar')"
      />
      <div>
        <span class="eyebrow">Paper Search Assistant</span>
        <h1>{{ pageTitle }}</h1>
      </div>
    </div>
    <div class="header-actions">
      <div class="account-chip">
        <el-icon><User /></el-icon>
        <span>{{ userStore.userName || '未登录' }}</span>
      </div>
      <el-button :icon="SwitchButton" type="primary" plain @click="logout">退出</el-button>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  height: 100%;
  min-width: 0;
  padding: 0 14px;
  border-bottom: 1px solid #d9e0e5;
  background: rgb(250 251 250 / 94%);
  backdrop-filter: blur(12px);
}

.header-left {
  display: flex;
  flex: 1 1 auto;
  gap: 10px;
  align-items: center;
  min-width: 0;
}

.icon-button {
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  border: 1px solid #d9e0e5;
  border-radius: 10px;
  background: #fff;
  color: #23313b;
}

.eyebrow {
  display: block;
  margin-bottom: 2px;
  color: #63703a;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .08em;
  text-transform: uppercase;
}

h1 {
  margin: 0;
  color: #172128;
  font-size: 18px;
  line-height: 1.18;
  white-space: nowrap;
}

.header-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex: 0 1 auto;
  min-width: 0;
}

.account-chip {
  display: inline-flex;
  gap: 7px;
  align-items: center;
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid #d9e0e5;
  border-radius: 999px;
  background: #fff;
  color: #25313a;
  font-size: 13px;
  min-width: 0;
  max-width: 180px;
}

.account-chip span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 720px) {
  .app-header {
    padding: 0 10px;
  }

  .eyebrow {
    display: none;
  }

  h1 {
    font-size: 16px;
  }

  .account-chip {
    display: none;
  }

  .header-actions {
    width: auto;
  }
}
</style>

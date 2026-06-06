<script setup lang="ts">
import {
  ChatDotRound,
  CirclePlus,
  Collection,
  DataAnalysis,
  UserFilled,
} from '@element-plus/icons-vue'
import {computed} from 'vue'
import {useRoute} from 'vue-router'
import {useUserstore} from '@/store/user'

defineProps<{
  collapsed?: boolean
}>()

const route = useRoute()
const userStore = useUserstore()
const activePath = computed(() => {
  if (route.path.startsWith('/index/users')) return '/index/users'
  if (route.path.startsWith('/index/addUser')) return '/index/addUser'
  if (route.path.startsWith('/index/library')) return '/index/library'
  return '/index/chat'
})
</script>

<template>
  <nav :class="['side-shell', { collapsed }]">
    <div class="brand-panel">
      <div class="brand-mark">
        <el-icon><DataAnalysis /></el-icon>
      </div>
      <div v-if="!collapsed" class="brand-copy">
        <strong>PaperLab</strong>
        <span>论文阅读工作台</span>
      </div>
    </div>

    <el-menu
        :default-active="activePath"
        class="nav-menu"
        :collapse="collapsed"
        :collapse-transition="false"
        :router="true"
    >
      <el-menu-item index="/index/chat">
        <el-icon><ChatDotRound /></el-icon>
        <template #title>论文搜索助手</template>
      </el-menu-item>
      <el-menu-item index="/index/library">
        <el-icon><Collection /></el-icon>
        <template #title>论文库</template>
      </el-menu-item>
      <el-menu-item v-if="userStore.isSuperuser" index="/index/users">
        <el-icon><UserFilled /></el-icon>
        <template #title>用户管理</template>
      </el-menu-item>
      <el-menu-item v-if="userStore.isSuperuser" index="/index/addUser">
        <el-icon><CirclePlus /></el-icon>
        <template #title>添加用户</template>
      </el-menu-item>
    </el-menu>

  </nav>
</template>

<style scoped>
.side-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 14px 10px;
  background: #111820;
  color: #eef4f5;
}

.side-shell.collapsed {
  align-items: center;
  padding-inline: 8px;
}

.brand-panel {
  display: flex;
  gap: 10px;
  align-items: center;
  min-height: 48px;
  padding: 4px 8px 16px;
}

.side-shell.collapsed .brand-panel {
  justify-content: center;
  padding-inline: 0;
}

.brand-mark {
  display: grid;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  place-items: center;
  border: 1px solid rgb(255 255 255 / 12%);
  border-radius: 12px;
  background: #d8f36a;
  color: #111820;
  font-size: 19px;
}

.brand-copy strong,
.brand-copy span {
  display: block;
  white-space: nowrap;
}

.brand-copy strong {
  color: #fff;
  font-size: 17px;
  letter-spacing: 0;
}

.brand-copy span {
  margin-top: 2px;
  color: #91a0a9;
  font-size: 12px;
}

.nav-menu {
  flex: 1;
  width: 100%;
  border-right: 0;
  background: transparent;
}

.nav-menu:not(.el-menu--collapse) {
  width: 100%;
}

.nav-menu :deep(.el-menu-item) {
  height: 42px;
  margin: 4px 0;
  border-radius: 12px;
  color: #c5d0d6;
}

.nav-menu :deep(.el-menu-item:hover) {
  background: rgb(255 255 255 / 7%);
  color: #fff;
}

.nav-menu :deep(.el-menu-item.is-active) {
  background: #f2f8ee;
  color: #111820;
  font-weight: 700;
}

.nav-menu :deep(.el-menu-tooltip__trigger) {
  justify-content: center;
}

@media (max-width: 860px) {
  .side-shell,
  .side-shell.collapsed {
    display: block;
    padding: 10px;
  }

  .brand-panel {
    padding-bottom: 10px;
  }

  .nav-menu :deep(.el-menu-item) {
    display: inline-flex;
    width: auto;
    margin-right: 6px;
  }
}
</style>

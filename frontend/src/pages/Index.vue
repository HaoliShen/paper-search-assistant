<script setup lang="ts">
import {onMounted, ref} from 'vue'
import AsideNavBar from '@/components/AsideNavBar.vue'
import Header from '@/components/Header.vue'
import {GetCurrentUser} from '@/request/api'
import {useUserstore} from '@/store/user'

const sidebarCollapsed = ref(false)
const userStore = useUserstore()

onMounted(async () => {
  try {
    const user = await GetCurrentUser()
    userStore.setUserFlags(user.is_superuser, user.is_active)
    if (user.username && user.username !== userStore.userName) {
      userStore.setAuth(user.username, userStore.token)
    }
  } catch {
    userStore.clearAuth()
  }
})
</script>

<template>
  <el-container :class="['app-shell', { collapsed: sidebarCollapsed }]">
    <el-aside :width="sidebarCollapsed ? '76px' : '236px'" class="app-aside">
      <AsideNavBar :collapsed="sidebarCollapsed" />
    </el-aside>
    <el-container class="app-body">
      <el-header height="70px" class="app-topbar">
        <Header
            :sidebar-collapsed="sidebarCollapsed"
            @toggle-sidebar="sidebarCollapsed = !sidebarCollapsed"
        />
      </el-header>
      <el-main class="app-main">
        <router-view v-slot="{ Component }">
          <KeepAlive>
            <component :is="Component" />
          </KeepAlive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  background: #f4f6f7;
}

.app-aside {
  position: sticky;
  top: 0;
  height: 100vh;
  overflow: hidden;
  background: #111820;
  box-shadow: 8px 0 24px rgb(17 24 32 / 10%);
  transition: width .18s ease;
}

.app-body {
  min-width: 0;
}

.app-topbar {
  position: sticky;
  top: 0;
  z-index: 12;
  padding: 0;
}

.app-main {
  min-width: 0;
  padding: 0;
}

@media (max-width: 860px) {
  .app-shell {
    display: block;
  }

  .app-aside {
    position: static;
    width: 100% !important;
    height: auto;
  }
}
</style>

<script setup lang="ts">
import {computed, onMounted, ref, watch} from 'vue'
import {ElMessage, ElMessageBox} from 'element-plus'
import {Delete, Refresh, Search, Switch, UserFilled} from '@element-plus/icons-vue'
import {DeleteUser, GetUserInfoByUserName, GetUserInfoList, UpdateUserStatus} from '@/request/api'
import {useUserstore} from '@/store/user'
import {useRoute, useRouter} from 'vue-router'

interface UserRow {
  username: string
  first_name: string
  last_name: string
  email: string
  is_active?: boolean
  is_superuser?: boolean
}

const userStore = useUserstore()
const route = useRoute()
const router = useRouter()
const tableData = ref<UserRow[]>([])
const selectedUser = ref<UserRow | null>(null)
const currentUser = ref<UserRow | null>(null)
const currentPage = ref(1)
const pageSize = ref(10)
const totalUsers = ref(0)
const loading = ref(false)
const detailLoading = ref(false)
const keyword = ref('')

const filteredUsers = computed(() => {
  const text = keyword.value.trim().toLowerCase()
  if (!text) return tableData.value
  return tableData.value.filter((user) => [
    user.username,
    user.first_name,
    user.last_name,
    user.email,
  ].some((value) => value.toLowerCase().includes(text)))
})

const selectedDisplayName = computed(() => {
  const user = selectedUser.value
  if (!user) return '未选择用户'
  return userDisplayName(user)
})

const activeUsers = computed(() => tableData.value.filter((user) => user.is_active !== false).length)

function normalizeUser(user: any): UserRow {
  return {
    username: user.username || user.userName || '',
    first_name: user.first_name || '',
    last_name: user.last_name || '',
    email: user.email || '',
    is_active: user.is_active,
    is_superuser: user.is_superuser,
  }
}

function userDisplayName(user: UserRow) {
  const fullName = `${user.first_name}${user.last_name}`.trim()
  return fullName || '未填写'
}

async function loadCurrentUser() {
  try {
    currentUser.value = normalizeUser(await GetUserInfoByUserName({userName: userStore.userName}))
    if (!selectedUser.value) {
      selectedUser.value = currentUser.value
    }
  } catch (error) {
    currentUser.value = {
      username: userStore.userName,
      first_name: '',
      last_name: '',
      email: '',
    }
  }
}

async function loadUsers() {
  loading.value = true
  try {
    const res = await GetUserInfoList({
      skip: (currentPage.value - 1) * pageSize.value,
      limit: pageSize.value,
    })
    tableData.value = res.users.map(normalizeUser)
    totalUsers.value = res.total
    const username = route.params.username
    const target = Array.isArray(username) ? username[0] : username
    if (target) {
      await selectUser(target, false)
    } else if (currentUser.value) {
      selectedUser.value = currentUser.value
    }
  } catch (error) {
    ElMessage.error('用户列表加载失败')
  } finally {
    loading.value = false
  }
}

async function selectUser(username: string, updateRoute = true) {
  detailLoading.value = true
  try {
    selectedUser.value = normalizeUser(await GetUserInfoByUserName({userName: username}))
    if (updateRoute) {
      await router.push({name: 'UserCenter', params: {username}})
    }
  } catch (error) {
    ElMessage.error('用户详情加载失败')
  } finally {
    detailLoading.value = false
  }
}

async function handleCurrentChange(page: number) {
  currentPage.value = page
  await loadUsers()
}

function handleRowClick(row: UserRow) {
  void selectUser(row.username)
}

async function toggleUserStatus(user: UserRow) {
  if (user.username === currentUser.value?.username && user.is_active !== false) {
    ElMessage.warning('不能停用当前管理员账户')
    return
  }
  try {
    const nextActive = user.is_active === false
    const updated = normalizeUser(await UpdateUserStatus(user.username, nextActive))
    ElMessage.success(nextActive ? '账户已启用' : '账户已禁用')
    if (selectedUser.value?.username === updated.username) {
      selectedUser.value = updated
    }
    await loadUsers()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '账户状态更新失败')
  }
}

async function deleteUser(user: UserRow) {
  if (user.username === currentUser.value?.username) {
    ElMessage.warning('不能删除当前管理员账户')
    return
  }
  try {
    await ElMessageBox.confirm(`确认删除用户 ${user.username}？删除后将不可恢复。`, '删除用户', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await DeleteUser(user.username)
    ElMessage.success('用户已删除')
    if (selectedUser.value?.username === user.username) {
      selectedUser.value = currentUser.value
    }
    await loadUsers()
  } catch (error: any) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(error?.response?.data?.detail || '删除失败')
  }
}

function toggleSelectedUserStatus() {
  if (!selectedUser.value) return
  void toggleUserStatus(selectedUser.value)
}

function deleteSelectedUser() {
  if (!selectedUser.value) return
  void deleteUser(selectedUser.value)
}

async function refreshAll() {
  await loadCurrentUser()
  await loadUsers()
}

watch(() => route.params.username, async (username) => {
  if (!username) return
  const target = Array.isArray(username) ? username[0] : username
  await selectUser(target, false)
})

onMounted(refreshAll)
</script>

<template>
  <section class="user-workspace">
    <div class="account-strip">
      <article class="metric-card primary">
        <span>当前账户</span>
        <strong>{{ currentUser?.username || userStore.userName }}</strong>
        <p>{{ currentUser?.email || '未填写邮箱' }}</p>
      </article>
      <article class="metric-card">
        <span>本页用户</span>
        <strong>{{ tableData.length }}</strong>
        <p>当前分页加载数量</p>
      </article>
      <article class="metric-card">
        <span>启用账户</span>
        <strong>{{ activeUsers }}</strong>
        <p>按当前页统计</p>
      </article>
    </div>

    <div class="user-grid">
      <section class="user-list-panel">
        <div class="panel-head">
          <div>
            <h2>用户列表</h2>
            <p>账户信息和详情已合并到本页，点击一行即可查看。</p>
          </div>
          <el-button :icon="Refresh" @click="refreshAll">刷新</el-button>
        </div>

        <div class="table-tools">
          <el-input
              v-model="keyword"
              :prefix-icon="Search"
              clearable
              placeholder="搜索当前页用户名、姓名或邮箱"
          />
        </div>

        <el-table
            v-loading="loading"
            :data="filteredUsers"
            class="user-table"
            stripe
            @row-click="handleRowClick"
        >
          <el-table-column prop="username" label="用户名" min-width="150" />
          <el-table-column label="姓名" min-width="150">
            <template #default="scope">
              {{ userDisplayName(scope.row) }}
            </template>
          </el-table-column>
          <el-table-column prop="email" label="邮箱" min-width="240" />
          <el-table-column label="权限" width="96">
            <template #default="scope">
              <el-tag v-if="scope.row.is_superuser" type="danger" size="small">管理员</el-tag>
              <el-tag v-else size="small">普通</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="92">
            <template #default="scope">
              <el-tag :type="scope.row.is_active === false ? 'info' : 'success'" size="small">
                {{ scope.row.is_active === false ? '停用' : '启用' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="170" fixed="right">
            <template #default="scope">
              <div class="row-actions" @click.stop>
                <el-button :icon="Switch" size="small" plain @click="toggleUserStatus(scope.row)">
                  {{ scope.row.is_active === false ? '启用' : '禁用' }}
                </el-button>
                <el-button :icon="Delete" size="small" type="danger" plain @click="deleteUser(scope.row)">
                  删除
                </el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>

        <el-pagination
            class="pagination"
            :current-page="currentPage"
            :page-size="pageSize"
            layout="prev, pager, next, total"
            :total="totalUsers"
            @current-change="handleCurrentChange"
        />
      </section>

      <aside class="user-detail-panel" v-loading="detailLoading">
        <div class="detail-avatar">
          <el-icon><UserFilled /></el-icon>
        </div>
        <span class="detail-kicker">账户详情</span>
        <h2>{{ selectedDisplayName }}</h2>
        <p class="detail-username">@{{ selectedUser?.username || 'none' }}</p>

        <div class="detail-fields">
          <div>
            <span>用户名</span>
            <strong>{{ selectedUser?.username || '-' }}</strong>
          </div>
          <div>
            <span>姓</span>
            <strong>{{ selectedUser?.first_name || '-' }}</strong>
          </div>
          <div>
            <span>名</span>
            <strong>{{ selectedUser?.last_name || '-' }}</strong>
          </div>
          <div>
            <span>邮箱</span>
            <strong>{{ selectedUser?.email || '-' }}</strong>
          </div>
          <div>
            <span>账户状态</span>
            <strong>{{ selectedUser?.is_active === false ? '停用' : '启用' }}</strong>
          </div>
          <div>
            <span>权限</span>
            <strong>{{ selectedUser?.is_superuser ? '管理员' : '普通用户' }}</strong>
          </div>
        </div>
        <div v-if="selectedUser" class="detail-actions">
          <el-button
              :icon="Switch"
              :disabled="selectedUser.username === currentUser?.username && selectedUser.is_active !== false"
              plain
              @click="toggleSelectedUserStatus"
          >
            {{ selectedUser.is_active === false ? '启用账户' : '禁用账户' }}
          </el-button>
          <el-button
              :icon="Delete"
              :disabled="selectedUser.username === currentUser?.username"
              type="danger"
              plain
              @click="deleteSelectedUser"
          >
            删除账户
          </el-button>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.user-workspace {
  display: grid;
  gap: 16px;
}

.account-strip {
  display: grid;
  grid-template-columns: 1.4fr repeat(2, minmax(150px, .7fr));
  gap: 12px;
}

.metric-card,
.user-list-panel,
.user-detail-panel {
  border: 1px solid #dce5ec;
  border-radius: 14px;
  background: rgb(255 255 255 / 92%);
  box-shadow: 0 12px 28px rgb(25 45 60 / 7%);
}

.metric-card {
  padding: 16px;
}

.metric-card.primary {
  background: #163247;
  color: #fff;
}

.metric-card span {
  display: block;
  color: #6d7b8a;
  font-size: 12px;
}

.metric-card.primary span,
.metric-card.primary p {
  color: #b9cbd6;
}

.metric-card strong {
  display: block;
  margin-top: 6px;
  color: #162433;
  font-size: 26px;
}

.metric-card.primary strong {
  color: #fff;
}

.metric-card p {
  margin-top: 4px;
  color: #73808f;
  font-size: 13px;
}

.user-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 330px;
  gap: 16px;
  align-items: start;
}

.user-list-panel,
.user-detail-panel {
  padding: 18px;
}

.panel-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 12px;
}

h2 {
  margin: 0;
  color: #172635;
  font-size: 19px;
}

.panel-head p,
.detail-username {
  margin-top: 5px;
  color: #718091;
  font-size: 13px;
}

.table-tools {
  margin-bottom: 12px;
}

.user-table {
  border: 1px solid #edf1f5;
  border-radius: 10px;
  overflow: hidden;
}

.user-table :deep(.el-table__row) {
  cursor: pointer;
}

.pagination {
  justify-content: flex-end;
  margin-top: 14px;
}

.row-actions {
  display: flex;
  gap: 6px;
}

.user-detail-panel {
  position: sticky;
  top: 94px;
}

.detail-avatar {
  display: grid;
  width: 62px;
  height: 62px;
  margin-bottom: 14px;
  place-items: center;
  border-radius: 18px;
  background: #e9f7f2;
  color: #167a6c;
  font-size: 32px;
}

.detail-kicker {
  color: #1b6f86;
  font-size: 12px;
  font-weight: 800;
}

.detail-fields {
  display: grid;
  gap: 10px;
  margin-top: 18px;
}

.detail-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 14px;
}

.detail-fields div {
  display: grid;
  gap: 4px;
  padding: 11px 12px;
  border: 1px solid #e1e9ef;
  border-radius: 10px;
  background: #f8fbfd;
}

.detail-fields span {
  color: #718091;
  font-size: 12px;
}

.detail-fields strong {
  min-width: 0;
  color: #1d2d3d;
  font-size: 14px;
  overflow-wrap: anywhere;
}

@media (max-width: 1080px) {
  .account-strip,
  .user-grid {
    grid-template-columns: 1fr;
  }

  .user-detail-panel {
    position: static;
  }
}
</style>

<script setup lang="ts">
import {computed, reactive, ref} from 'vue'
import type {FormInstance, FormRules} from 'element-plus'
import {ElMessage} from 'element-plus'
import {Lock, User, Key, Right} from '@element-plus/icons-vue'
import {useRouter} from 'vue-router'
import {GetCurrentUser, LoginApi} from '@/request/api'
import {useUserstore} from '@/store/user'

const userStore = useUserstore()
const router = useRouter()
const ruleFormRef = ref<FormInstance>()
const submitting = ref(false)

const ruleForm = reactive({
  userName: '',
  password: '',
  role: 'normal',
  adminKey: '',
})

const isAdminMode = computed(() => ruleForm.role === 'admin')

const rules = reactive<FormRules<typeof ruleForm>>({
  userName: [{required: true, message: '请输入用户名', trigger: 'blur'}],
  password: [{required: true, message: '请输入密码', trigger: 'blur'}],
  adminKey: [{
    validator: (_rule, value, callback) => {
      if (isAdminMode.value && !value) callback(new Error('管理员登录需要输入管理员密钥'))
      else callback()
    },
    trigger: 'blur',
  }],
})

function setRole(role: 'normal' | 'admin') {
  ruleForm.role = role
  if (role === 'normal') {
    ruleForm.adminKey = ''
  }
  ruleFormRef.value?.clearValidate('adminKey')
}

const submitForm = (formEl: FormInstance | undefined) => {
  if (!formEl || submitting.value) return
  formEl.validate(async (valid) => {
    if (!valid) {
      ElMessage.error('请完整填写登录信息')
      return
    }
    submitting.value = true
    try {
      const res = await LoginApi({
        username: ruleForm.userName,
        password: ruleForm.password,
        is_superuser: isAdminMode.value,
        admin_key: ruleForm.adminKey,
      })
      userStore.setAuth(ruleForm.userName, res.access_token)
      const currentUser = await GetCurrentUser()
      userStore.setUserFlags(currentUser.is_superuser, currentUser.is_active)
      await router.push('/index/chat')
      ElMessage.success('登录成功')
    } catch (error: any) {
      const detail = error?.response?.data?.detail
      if (detail === 'User account is disabled') {
        ElMessage.error('该账户已被禁用，请联系管理员')
      } else if (detail === 'Invalid administrator key') {
        ElMessage.error('管理员密钥错误')
      } else if (detail === 'User is not an administrator') {
        ElMessage.error('该账户不是管理员账户')
      } else if (detail === 'Administrator account requires administrator login') {
        ElMessage.error('管理员账户登录需要选择管理员用户并输入密钥')
      } else {
        ElMessage.error('登录失败，请检查用户名和密码')
      }
      userStore.clearAuth()
    } finally {
      submitting.value = false
    }
  })
}

function jumpToRegister() {
  router.push('/register')
}
</script>

<template>
  <section class="auth-card" aria-label="登录表单">
    <div class="auth-heading">
      <span>PaperLab</span>
      <h1>登录论文工作台</h1>
      <p>请选择账户类型后登录。管理员账户必须输入管理员密钥。</p>
    </div>

    <el-form
        ref="ruleFormRef"
        :model="ruleForm"
        :rules="rules"
        label-position="top"
        class="auth-form"
        @submit.prevent
    >
      <div class="role-field">
        <div class="field-label">账户类型</div>
        <div class="role-switch" role="tablist" aria-label="账户类型">
          <button
              type="button"
              class="role-option"
              :class="{ active: ruleForm.role === 'normal' }"
              :aria-selected="ruleForm.role === 'normal'"
              role="tab"
              @click="setRole('normal')"
          >
            <el-icon><User /></el-icon>
            <span>普通用户</span>
          </button>
          <button
              type="button"
              class="role-option"
              :class="{ active: ruleForm.role === 'admin' }"
              :aria-selected="ruleForm.role === 'admin'"
              role="tab"
              @click="setRole('admin')"
          >
            <el-icon><Key /></el-icon>
            <span>管理员用户</span>
          </button>
        </div>
      </div>

      <el-form-item label="用户名" prop="userName">
        <el-input v-model="ruleForm.userName" :prefix-icon="User" autocomplete="username" placeholder="username" />
      </el-form-item>

      <el-form-item label="密码" prop="password">
        <el-input
            v-model="ruleForm.password"
            :prefix-icon="Lock"
            autocomplete="current-password"
            placeholder="password"
            show-password
            type="password"
            @keydown.enter="submitForm(ruleFormRef)"
        />
      </el-form-item>

      <el-form-item v-if="isAdminMode" label="管理员密钥" prop="adminKey">
        <el-input
            v-model="ruleForm.adminKey"
            :prefix-icon="Key"
            placeholder="管理员密钥"
            show-password
            type="password"
            @keydown.enter="submitForm(ruleFormRef)"
        />
      </el-form-item>

      <el-button :loading="submitting" class="submit-button" type="primary" @click="submitForm(ruleFormRef)">
        <span>登录</span>
        <el-icon><Right /></el-icon>
      </el-button>

      <button class="text-link" type="button" @click="jumpToRegister">
        没有账号？注册新用户
      </button>
    </el-form>
  </section>
</template>

<style scoped>
.auth-card {
  width: min(440px, 100%);
  padding: 28px;
  border: 1px solid #d7e0e4;
  border-radius: 16px;
  background: #fdfefe;
  box-shadow: 0 20px 54px rgb(13 35 50 / 24%);
}

.auth-heading span {
  display: inline-flex;
  min-height: 28px;
  align-items: center;
  padding: 0 11px;
  border: 1px solid #cfe2d5;
  border-radius: 999px;
  background: #edf7ef;
  color: #285b3b;
  font-size: 12px;
  font-weight: 900;
}

.auth-heading h1 {
  margin: 16px 0 8px;
  color: #13242d;
  font-size: 27px;
  line-height: 1.2;
}

.auth-heading p {
  margin: 0 0 20px;
  color: #60717a;
  line-height: 1.6;
}

.auth-form :deep(.el-form-item__label) {
  color: #26343d;
  font-weight: 800;
}

.field-label {
  margin-bottom: 8px;
  color: #26343d;
  font-size: 14px;
  font-weight: 800;
}

.role-field {
  margin-bottom: 18px;
}

.role-switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
  padding: 5px;
  border: 1px solid #d6e0e5;
  border-radius: 12px;
  background: #eef3f5;
}

.role-option {
  display: inline-flex;
  min-height: 42px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: transparent;
  color: #53636b;
  cursor: pointer;
  font: inherit;
  font-weight: 850;
}

.role-option.active {
  border-color: #2f6f4c;
  background: #ffffff;
  color: #163c2a;
  box-shadow: 0 8px 18px rgb(25 60 42 / 12%);
}

.role-option:focus-visible {
  outline: 3px solid rgb(47 111 76 / 22%);
  outline-offset: 2px;
}

.auth-form :deep(.el-input__wrapper) {
  min-height: 42px;
  border-radius: 10px;
}

.submit-button {
  width: 100%;
  min-height: 44px;
  margin-top: 4px;
  border-radius: 10px;
  background: #193948;
  border-color: #193948;
  font-weight: 900;
}

.text-link {
  width: 100%;
  margin-top: 14px;
  border: 0;
  background: transparent;
  color: #285b3b;
  cursor: pointer;
  font: inherit;
  font-weight: 800;
}

@media (max-width: 520px) {
  .auth-card {
    padding: 22px;
  }

  .role-switch {
    grid-template-columns: 1fr;
  }
}
</style>

<script setup lang="ts">
import {computed, reactive, ref} from 'vue'
import type {FormInstance, FormRules} from 'element-plus'
import {ElMessage} from 'element-plus'
import {Key, Lock, Message, Right, User} from '@element-plus/icons-vue'
import {useRouter} from 'vue-router'
import {RegisterApi} from '@/request/api'

const router = useRouter()
const ruleFormRef = ref<FormInstance>()
const submitting = ref(false)

const registerForm = reactive({
  userName: '',
  password: '',
  first_name: '',
  last_name: '',
  email: '',
  role: 'normal',
  adminKey: '',
})

const isAdminMode = computed(() => registerForm.role === 'admin')

const rules = reactive<FormRules<typeof registerForm>>({
  userName: [{required: true, message: '请输入用户名', trigger: 'blur'}],
  password: [{required: true, message: '请输入密码', trigger: 'blur'}],
  email: [
    {required: true, message: '请输入邮箱', trigger: 'blur'},
    {type: 'email', message: '请输入有效邮箱', trigger: 'blur'},
  ],
  adminKey: [{
    validator: (_rule, value, callback) => {
      if (isAdminMode.value && !value) callback(new Error('管理员注册需要输入管理员密钥'))
      else callback()
    },
    trigger: 'blur',
  }],
})

function setRole(role: 'normal' | 'admin') {
  registerForm.role = role
  if (role === 'normal') {
    registerForm.adminKey = ''
  }
  ruleFormRef.value?.clearValidate('adminKey')
}

const submitForm = (formEl: FormInstance | undefined) => {
  if (!formEl || submitting.value) return
  formEl.validate(async (valid) => {
    if (!valid) {
      ElMessage.error('请完整填写注册信息')
      return
    }
    submitting.value = true
    try {
      await RegisterApi({
        username: registerForm.userName,
        password: registerForm.password,
        first_name: registerForm.first_name,
        last_name: registerForm.last_name,
        email: registerForm.email,
        is_superuser: isAdminMode.value,
        admin_key: registerForm.adminKey,
      })
      ElMessage.success('注册成功，请登录')
      await router.push('/')
    } catch (error: any) {
      const detail = error?.response?.data?.detail
      if (detail === 'Invalid administrator key') {
        ElMessage.error('管理员密钥错误')
      } else if (detail === 'Username already registered') {
        ElMessage.error('用户名已存在')
      } else {
        ElMessage.error('注册失败，请重新输入')
      }
    } finally {
      submitting.value = false
    }
  })
}

function jumpToLogin() {
  router.push('/')
}
</script>

<template>
  <section class="auth-card register-card" aria-label="注册表单">
    <div class="auth-heading">
      <span>PaperLab</span>
      <h1>注册新账户</h1>
      <p>填写账户信息，并选择普通用户或管理员用户。</p>
    </div>

    <el-form
        ref="ruleFormRef"
        :model="registerForm"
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
              :class="{ active: registerForm.role === 'normal' }"
              role="tab"
              :aria-selected="registerForm.role === 'normal'"
              @click="setRole('normal')"
          >
            <el-icon><User /></el-icon>
            <span>普通用户</span>
          </button>
          <button
              type="button"
              class="role-option"
              :class="{ active: registerForm.role === 'admin' }"
              role="tab"
              :aria-selected="registerForm.role === 'admin'"
              @click="setRole('admin')"
          >
            <el-icon><Key /></el-icon>
            <span>管理员用户</span>
          </button>
        </div>
      </div>

      <div class="field-grid">
        <el-form-item label="用户名" prop="userName">
          <el-input v-model="registerForm.userName" :prefix-icon="User" autocomplete="username" placeholder="username" />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input v-model="registerForm.password" :prefix-icon="Lock" show-password type="password" placeholder="password" />
        </el-form-item>
      </div>

      <div class="field-grid">
        <el-form-item label="名" prop="first_name">
          <el-input v-model="registerForm.first_name" placeholder="First name" />
        </el-form-item>

        <el-form-item label="姓" prop="last_name">
          <el-input v-model="registerForm.last_name" placeholder="Last name" />
        </el-form-item>
      </div>

      <el-form-item label="邮箱" prop="email">
        <el-input v-model="registerForm.email" :prefix-icon="Message" autocomplete="email" placeholder="name@example.com" />
      </el-form-item>

      <el-form-item v-if="isAdminMode" label="管理员密钥" prop="adminKey">
        <el-input v-model="registerForm.adminKey" :prefix-icon="Key" show-password type="password" placeholder="管理员密钥" />
      </el-form-item>

      <el-button :loading="submitting" class="submit-button" type="primary" @click="submitForm(ruleFormRef)">
        <span>创建账户</span>
        <el-icon><Right /></el-icon>
      </el-button>

      <button class="text-link" type="button" @click="jumpToLogin">
        已有账号？返回登录
      </button>
    </el-form>
  </section>
</template>

<style scoped>
.auth-card {
  width: min(500px, 100%);
  padding: 26px;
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

.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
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

@media (max-width: 620px) {
  .auth-card {
    padding: 22px;
  }

  .field-grid {
    grid-template-columns: 1fr;
  }

  .role-switch {
    grid-template-columns: 1fr;
  }
}
</style>

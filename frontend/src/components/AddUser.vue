<script setup lang="ts">
import {computed, reactive, ref} from 'vue'
import type {FormInstance, FormRules} from 'element-plus'
import {ElMessage} from 'element-plus'
import {CirclePlus, Key, Lock, Message, User, UserFilled} from '@element-plus/icons-vue'
import {RegisterApi} from '@/request/api'

const ruleFormRef = ref<FormInstance>()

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

const rules: FormRules = {
  userName: [{required: true, message: '请输入用户名', trigger: 'blur'}],
  password: [{required: true, message: '请输入密码', trigger: 'blur'}],
  email: [
    {required: true, message: '请输入邮箱', trigger: 'blur'},
    {type: 'email', message: '请输入有效邮箱', trigger: 'blur'},
  ],
  adminKey: [{
    validator: (_rule, value, callback) => {
      if (isAdminMode.value && !value) callback(new Error('创建管理员需要管理员密钥'))
      else callback()
    },
    trigger: 'blur',
  }],
}

function resetForm() {
  registerForm.userName = ''
  registerForm.password = ''
  registerForm.first_name = ''
  registerForm.last_name = ''
  registerForm.email = ''
  registerForm.role = 'normal'
  registerForm.adminKey = ''
}

function setRole(role: 'normal' | 'admin') {
  registerForm.role = role
  if (role === 'normal') {
    registerForm.adminKey = ''
  }
  ruleFormRef.value?.clearValidate('adminKey')
}

const submitForm = (formEl: FormInstance | undefined) => {
  if (!formEl) return
  formEl.validate(async (valid) => {
    if (!valid) {
      ElMessage.error('添加失败，请检查必填项')
      return
    }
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
      ElMessage.success('添加成功')
      resetForm()
      formEl.clearValidate()
    } catch (e: any) {
      const detail = e?.response?.data?.detail
      if (detail === 'Invalid administrator key') ElMessage.error('管理员密钥错误')
      else if (detail === 'Username already registered') ElMessage.error('用户名已存在')
      else ElMessage.error('添加失败，请重新输入')
    }
  })
}
</script>

<template>
  <section class="add-user-page">
    <div class="form-card">
      <div class="form-head">
        <div class="form-icon">
          <el-icon><UserFilled /></el-icon>
        </div>
        <div>
          <h2>添加用户</h2>
          <p>创建普通用户或管理员用户；管理员账户必须提供管理员密钥。</p>
        </div>
      </div>

      <el-form
          ref="ruleFormRef"
          :model="registerForm"
          :rules="rules"
          label-position="top"
          class="user-form"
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

        <div class="form-grid">
          <el-form-item label="用户名" prop="userName">
            <el-input v-model="registerForm.userName" autocomplete="off" placeholder="username" />
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input v-model="registerForm.password" :prefix-icon="Lock" type="password" autocomplete="off" show-password />
          </el-form-item>

          <el-form-item label="名" prop="first_name">
            <el-input v-model="registerForm.first_name" autocomplete="off" placeholder="First name" />
          </el-form-item>

          <el-form-item label="姓" prop="last_name">
            <el-input v-model="registerForm.last_name" autocomplete="off" placeholder="Last name" />
          </el-form-item>
        </div>

        <el-form-item label="邮箱" prop="email">
          <el-input v-model="registerForm.email" :prefix-icon="Message" autocomplete="off" placeholder="name@example.com" />
        </el-form-item>

        <el-form-item v-if="isAdminMode" label="管理员密钥" prop="adminKey">
          <el-input v-model="registerForm.adminKey" :prefix-icon="Key" show-password type="password" placeholder="管理员密钥" />
        </el-form-item>

        <div class="form-actions">
          <el-button @click="resetForm">清空</el-button>
          <el-button :icon="CirclePlus" type="primary" @click="submitForm(ruleFormRef)">添加用户</el-button>
        </div>
      </el-form>
    </div>
  </section>
</template>

<style scoped>
.add-user-page {
  display: grid;
  min-height: calc(100vh - 70px);
  padding: 24px;
  place-items: center;
}

.form-card {
  width: min(760px, 100%);
  padding: 22px;
  border: 1px solid #dce5ec;
  border-radius: 16px;
  background: rgb(255 255 255 / 94%);
  box-shadow: 0 14px 32px rgb(25 45 60 / 8%);
}

.form-head {
  display: flex;
  gap: 14px;
  align-items: center;
  margin-bottom: 18px;
  padding-bottom: 16px;
  border-bottom: 1px solid #e6edf4;
}

.form-icon {
  display: grid;
  width: 48px;
  height: 48px;
  place-items: center;
  border-radius: 14px;
  background: #e9f7f2;
  color: #167a6c;
  font-size: 24px;
}

h2 {
  margin: 0;
  color: #172635;
  font-size: 20px;
}

p {
  margin-top: 5px;
  color: #718091;
  font-size: 13px;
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

.field-label {
  margin-bottom: 8px;
  color: #26343d;
  font-size: 14px;
  font-weight: 800;
}

.role-field {
  margin-bottom: 18px;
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

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 14px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 6px;
}

@media (max-width: 680px) {
  .form-grid {
    grid-template-columns: 1fr;
  }

  .role-switch {
    grid-template-columns: 1fr;
  }
}
</style>

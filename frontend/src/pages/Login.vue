<script setup lang="ts">
import LoginForm from '@/components/LoginForm.vue'
</script>

<template>
  <main class="auth-page">
    <section class="auth-copy" aria-label="系统说明">
      <div class="mark">PL</div>
      <p class="eyebrow">PaperLab</p>
      <h1>论文检索与问答工作台</h1>
      <p class="lead">登录后进入论文库、搜索助手和用户权限管理。</p>
    </section>
    <LoginForm />
  </main>
</template>

<style scoped>
.auth-page {
  display: grid;
  grid-template-columns: minmax(280px, 420px) minmax(360px, 440px);
  gap: clamp(28px, 6vw, 72px);
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: clamp(22px, 5vw, 56px);
  background:
    linear-gradient(105deg, rgb(13 31 42 / 92%), rgb(17 58 61 / 76)),
    url('@/assets/images/background.jpeg') center / cover;
  color: #f7fbfc;
}

.auth-copy {
  max-width: 420px;
}

.mark {
  display: grid;
  width: 54px;
  height: 54px;
  place-items: center;
  border-radius: 14px;
  background: #f4d35e;
  color: #13232d;
  font-weight: 950;
  letter-spacing: 0;
}

.eyebrow {
  margin: 20px 0 10px;
  color: #f4d35e;
  font-size: 13px;
  font-weight: 900;
  text-transform: uppercase;
}

h1 {
  margin: 0;
  font-size: clamp(32px, 4.8vw, 52px);
  line-height: 1.08;
  letter-spacing: 0;
}

.lead {
  margin: 16px 0 0;
  color: #d0dcdf;
  font-size: 16px;
  line-height: 1.65;
}

@media (max-width: 900px) {
  .auth-page {
    grid-template-columns: 1fr;
    gap: 22px;
    justify-items: center;
  }

  .auth-copy {
    width: min(440px, 100%);
  }
}
</style>

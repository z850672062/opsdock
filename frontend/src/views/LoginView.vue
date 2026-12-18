<template>
  <div class="login-wrap">
    <div class="login-card">
      <div class="login-brand">
        <div class="brand-mark big">OD</div>
        <div>
          <div class="login-title">{{ auth.status?.site_name || 'OpsDock' }}</div>
          <div class="login-sub">运维码头 · 把散落的平台、工具和设备停靠到一个工作台</div>
        </div>
      </div>

      <template v-if="!initialized">
        <n-alert type="info" :bordered="false" style="margin-bottom: 16px">
          首次使用，请设置管理员口令（至少 6 位）。之后可以在“系统设置”中修改。
        </n-alert>
        <n-form label-placement="top" @submit.prevent="submit">
          <n-form-item label="管理员口令">
            <n-input v-model:value="passcode" type="password" show-password-on="click" placeholder="至少 6 位" size="large" @keyup.enter="submit" />
          </n-form-item>
          <n-form-item label="确认口令">
            <n-input v-model:value="confirm" type="password" show-password-on="click" placeholder="再输入一次" size="large" @keyup.enter="submit" />
          </n-form-item>
          <n-button type="primary" block size="large" :loading="loading" @click="submit">初始化并进入</n-button>
        </n-form>
      </template>

      <template v-else>
        <n-form label-placement="top" @submit.prevent="submit">
          <n-form-item label="管理员口令">
            <n-input v-model:value="passcode" type="password" show-password-on="click" placeholder="请输入口令" size="large" @keyup.enter="submit" />
          </n-form-item>
          <n-button type="primary" block size="large" :loading="loading" @click="submit">进入 {{ auth.status?.site_name || 'OpsDock' }}</n-button>
        </n-form>
      </template>

      <div class="login-foot muted">开源自托管 · MIT License · v{{ auth.status?.version || '0.1.0' }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useAuthStore } from '../stores/auth';
import { message } from '../ui';
import { errorMessage } from '../utils/format';

const auth = useAuthStore();
const router = useRouter();
const route = useRoute();

const passcode = ref('');
const confirm = ref('');
const loading = ref(false);
const initialized = computed(() => !!auth.status?.initialized);

onMounted(async () => {
  if (!auth.loaded) await auth.refresh();
});

async function submit() {
  if (passcode.value.length < 6) return message.warning('口令至少 6 位');
  if (!initialized.value && passcode.value !== confirm.value) return message.warning('两次输入的口令不一致');
  loading.value = true;
  try {
    if (initialized.value) await auth.login(passcode.value);
    else await auth.init(passcode.value);
    message.success(initialized.value ? '登录成功' : '初始化完成');
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/';
    router.replace(redirect);
  } catch (err) {
    message.error(errorMessage(err));
  } finally {
    loading.value = false;
  }
}
</script>

<style scoped>
.login-wrap {
  min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px;
  background: radial-gradient(1200px 600px at 20% 0%, rgba(47, 111, 237, .16), transparent 60%),
    radial-gradient(900px 500px at 100% 100%, rgba(26, 167, 236, .14), transparent 55%), #f5f7fb;
}
.login-card {
  width: 420px; max-width: 94vw; background: #fff; border: 1px solid #e6e9f0; border-radius: 16px;
  padding: 28px; box-shadow: 0 18px 50px rgba(20, 40, 80, .10);
}
.login-brand { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; }
.brand-mark {
  width: 44px; height: 44px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #2f6fed, #1aa7ec); color: #fff; font-weight: 700; font-size: 16px;
}
.login-title { font-size: 20px; font-weight: 700; color: #1f2937; }
.login-sub { font-size: 12px; color: #6b7280; margin-top: 2px; }
.login-foot { margin-top: 18px; text-align: center; font-size: 12px; color: #9ca3af; }
</style>

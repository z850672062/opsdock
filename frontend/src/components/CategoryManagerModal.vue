<template>
  <n-modal :show="show" preset="card" title="管理分类" :style="{ width: '620px', maxWidth: '94vw' }" @update:show="onShowChange">
    <div class="add-row">
      <n-input v-model:value="newName" placeholder="新分类名称（回车添加）" maxlength="64" @keyup.enter="addCategory(null)" />
      <n-select v-model:value="newParent" :options="parentOptions" style="width: 150px" />
      <n-button type="primary" @click="addCategory(newParent || null)">添加</n-button>
    </div>

    <div class="cat-list">
      <template v-for="root in roots" :key="root.id">
        <div class="cat-row">
          <n-input size="small" :value="root.name" @update:value="(v: string) => (root.name = v)" @blur="rename(root)" />
          <n-button size="tiny" quaternary @click="move(root, -1)" title="上移">↑</n-button>
          <n-button size="tiny" quaternary @click="move(root, 1)" title="下移">↓</n-button>
          <n-button size="tiny" secondary @click="addChild(root.id)">+ 子分类</n-button>
          <n-button size="tiny" quaternary type="error" @click="remove(root)">删除</n-button>
        </div>
        <div v-for="child in childrenOf(root.id)" :key="child.id" class="cat-row child">
          <n-input size="small" :value="child.name" @update:value="(v: string) => (child.name = v)" @blur="rename(child)" />
          <n-button size="tiny" quaternary @click="move(child, -1)" title="上移">↑</n-button>
          <n-button size="tiny" quaternary @click="move(child, 1)" title="下移">↓</n-button>
          <n-button size="tiny" quaternary type="error" @click="remove(child)">删除</n-button>
        </div>
      </template>
      <n-empty v-if="!cats.length" description="还没有分类" size="small" style="margin: 18px 0" />
    </div>
    <template #footer>
      <div class="modal-footer"><n-button type="primary" @click="onShowChange(false)">完成</n-button></div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import type { Category } from '../api';
import { categoriesApi } from '../api';
import { dialog, message } from '../ui';
import { errorMessage } from '../utils/format';

const props = defineProps<{ show: boolean; scope?: 'link' | 'tool' }>();
const emit = defineEmits<{ (e: 'update:show', v: boolean): void; (e: 'changed'): void }>();

const cats = ref<Category[]>([]);
const newName = ref('');
const newParent = ref<number | null>(null);

const roots = computed(() => cats.value.filter((c) => c.parent_id === null).sort((a, b) => a.sort_order - b.sort_order || a.id - b.id));
const parentOptions = computed(() => [
  { label: '作为一级分类', value: null as number | null },
  ...roots.value.map((r) => ({ label: `属「${r.name}」`, value: r.id as number | null })),
]);
function childrenOf(id: number) {
  return cats.value.filter((c) => c.parent_id === id).sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);
}

async function load() {
  try {
    cats.value = await categoriesApi.list(props.scope || 'link');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

watch(
  () => props.show,
  (v) => {
    if (v) {
      newName.value = '';
      newParent.value = null;
      load();
    }
  },
);

function onShowChange(v: boolean) {
  emit('update:show', v);
}

async function addCategory(parentId: number | null) {
  const name = newName.value.trim();
  if (!name) return;
  try {
    await categoriesApi.create({ scope: props.scope || 'link', name, parent_id: parentId });
    newName.value = '';
    await load();
    emit('changed');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function addChild(rootId: number) {
  newParent.value = rootId;
  const rootName = cats.value.find((c) => c.id === rootId)?.name || '';
  message.info(`请在顶部输入框填写子分类名称并点击“添加”（将添加到「${rootName}」下）`);
  nextTick(() => {
    const el = document.querySelector<HTMLInputElement>('.add-row input');
    el?.focus();
  });
}

async function rename(cat: Category) {
  const name = cat.name.trim();
  if (!name) {
    await load();
    return;
  }
  const original = cats.value.find((c) => c.id === cat.id);
  if (!original) return;
  try {
    await categoriesApi.update(cat.id, { name });
    emit('changed');
  } catch (err) {
    message.error(errorMessage(err));
    await load();
  }
}

async function move(cat: Category, dir: -1 | 1) {
  const siblings = cat.parent_id === null ? roots.value : childrenOf(cat.parent_id);
  const idx = siblings.findIndex((c) => c.id === cat.id);
  const other = siblings[idx + dir];
  if (!other) return;
  try {
    await Promise.all([
      categoriesApi.update(cat.id, { sort_order: other.sort_order }),
      categoriesApi.update(other.id, { sort_order: cat.sort_order }),
    ]);
    await load();
    emit('changed');
  } catch (err) {
    message.error(errorMessage(err));
  }
}

function remove(cat: Category) {
  dialog.warning({
    title: '删除分类',
    content: `确定删除分类「${cat.name}」吗？该分类下的链接会变成“未分类”。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await categoriesApi.remove(cat.id);
        await load();
        emit('changed');
      } catch (err) {
        message.error(errorMessage(err));
      }
    },
  });
}
</script>

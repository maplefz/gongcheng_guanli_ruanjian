<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import {
  Collapse as TCollapse,
  CollapsePanel as TCollapsePanel,
  MessagePlugin,
} from 'tdesign-vue-next';

import {
  bulkDeleteKVValues,
  deleteKVValue,
  getKVConfig,
  getKVValue,
  listKVRecords,
  putKVValue,
  saveKVConfig,
  setKVInspected,
  testKVConnection,
} from '../api/kv';
import Field from '../components/Field.vue';
import type { KVRecord } from '../types';
import { icons } from '../components/icons';

/**
 * 试块记录页：混凝土试块（Cloudflare Workers KV）记录管理。
 *
 * 约定（与 Worker 侧一致）：key = batch-<时间戳>-<随机数>，
 * value = {date:"浇筑日期", id:"浇筑标号/浇筑部位", project:"项目简称", inspected:bool}。
 *
 * 额度设计（方案 A）：
 * - 服务端分页，默认每页 10 条，只对当前页读 KV value，所以每页 10 次 read；
 * - key 列表由后端缓存 60 秒，翻页 / 切筛选不重复 list；
 * - 项目 / 标号 / 部位 / 日期等元数据取自后端本地索引表，不额外读 KV；
 * - KV 数据**只在本页挂载时加载**，离开本页不再请求。
 * - 连接配置属一次设置长期不动，收进折叠面板，默认收起。
 */
const LinkIcon = icons.link;

const WORKER_SITE = 'https://syk.013300.xyz/';

const accountId = ref('');
const namespaceId = ref('');
const apiToken = ref('');
const tokenHint = ref('');
const configured = ref(false);
const savingCfg = ref(false);
const testing = ref(false);
/** 折叠面板当前展开项：默认空数组 = 收起 */
const configPanels = ref<string[]>([]);

const records = ref<KVRecord[]>([]);
const loading = ref(false);
const selectedRowKeys = ref<string[]>([]);
const pendingKey = ref('');

const filterProject = ref('');
const filterLocation = ref('');
/** 筛选项来自后端本地索引，不随当前页变化（否则翻页后就选不到别的项目了） */
const projectChoices = ref<string[]>([]);
const locationChoices = ref<string[]>([]);

/** 分页：每页 10 条，可选 10 / 20 / 50 */
const pageNo = ref(1);
const pageSize = ref(10);
const total = ref(0);
const PAGE_SIZE_OPTIONS = [10, 20, 50];

/** KV 里有、本地索引没收录的条数；>0 时提示用户点「立即同步」 */
const unknownCount = ref(0);
/** 上次 list 时间（后端返回），用于「上次同步 hh:mm」 */
const syncedAt = ref('');

const valueVisible = ref(false);
const currentKey = ref('');
const currentValue = ref('');
const valueEncoding = ref('utf-8');
const valueLoading = ref(false);
const savingValue = ref(false);

/** 表格固定高度并纵向滚动，避免几百条记录把页面撑长 */
const TABLE_MAX_HEIGHT = 420;

/**
 * 筛选下拉最多露出 3 个候选项，超出滚动。
 *
 * TDesign Select 内部会用 `_objectSpread({overlayClassName: [...]}, popupEvents)`
 * 覆盖掉外部传入的 popupProps（className / style 都传不到弹层），
 * 所以改成「本页挂载期间给 body 打标记」，由 index.css 里的
 * `body.testblocks-scope .t-select__dropdown .t-popup__content` 限定高度。
 */
const BODY_SCOPE_CLASS = 'testblocks-scope';

const columns = [
  { colKey: 'row-select', type: 'multiple' as const, width: 56 },
  { colKey: 'project', title: '项目', width: 160, ellipsis: true },
  { colKey: 'grade', title: '浇筑标号', width: 110 },
  { colKey: 'location', title: '浇筑部位', width: 220, ellipsis: true },
  { colKey: 'date', title: '浇筑日期', width: 130 },
  { colKey: 'inspected', title: '资料送检', width: 130 },
  { colKey: 'op', title: '操作', width: 120 },
];

const configHeader = computed(() =>
  configured.value ? '连接配置 · 已连接 Cloudflare KV' : '连接配置 · 尚未配置',
);

const projectOptions = computed(() =>
  projectChoices.value.map((value) => ({ label: value, value })),
);

/** 浇筑部位选项跟着项目筛选走，避免选到当前项目里不存在的部位 */
const locationOptions = computed(() =>
  locationChoices.value.map((value) => ({ label: value, value })),
);

/** 「上次同步 10:32」 */
const syncedLabel = computed(() => {
  if (!syncedAt.value) return '';
  const time = new Date(syncedAt.value);
  if (Number.isNaN(time.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(time.getHours())}:${pad(time.getMinutes())}`;
});

const loadConfig = async () => {
  try {
    const cfg = await getKVConfig();
    accountId.value = cfg.account_id;
    namespaceId.value = cfg.namespace_id;
    tokenHint.value = cfg.token_hint;
    configured.value = cfg.configured;
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

const handleSaveConfig = async () => {
  if (!accountId.value.trim() || !namespaceId.value.trim()) {
    MessagePlugin.error('请填写 Account ID 与 Namespace ID');
    return;
  }
  savingCfg.value = true;
  try {
    const cfg = await saveKVConfig({
      account_id: accountId.value.trim(),
      namespace_id: namespaceId.value.trim(),
      api_token: apiToken.value.trim(),
    });
    tokenHint.value = cfg.token_hint;
    configured.value = cfg.configured;
    apiToken.value = '';
    MessagePlugin.success('连接配置已保存');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    savingCfg.value = false;
  }
};

const handleTest = async () => {
  testing.value = true;
  try {
    const result = await testKVConnection();
    const sample = result.sample_keys?.length ? `，示例 key：${result.sample_keys[0]}` : '，当前无数据';
    MessagePlugin.success(`连接成功${sample}`);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    testing.value = false;
  }
};

const loadRecords = async (opts: { refresh?: boolean; backfill?: boolean } = {}) => {
  if (!configured.value) return;
  loading.value = true;
  try {
    const page = await listKVRecords({
      page: pageNo.value,
      pageSize: pageSize.value,
      project: filterProject.value,
      location: filterLocation.value,
      refresh: opts.refresh,
      backfill: opts.backfill,
    });
    records.value = page.records;
    total.value = page.total;
    pageNo.value = page.page;
    projectChoices.value = page.projects;
    locationChoices.value = page.locations;
    unknownCount.value = page.unknown_count;
    syncedAt.value = page.synced_at;
    selectedRowKeys.value = [];

    // 筛选项已被删光：清掉后由 watcher 重新拉一次，避免停在空表上
    if (filterProject.value && !page.projects.includes(filterProject.value)) {
      filterProject.value = '';
      return;
    }
    if (filterLocation.value && !page.locations.includes(filterLocation.value)) {
      filterLocation.value = '';
      return;
    }
    if (page.backfilled > 0) {
      MessagePlugin.success(`已补录 ${page.backfilled} 条记录的元数据`);
    }
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    loading.value = false;
  }
};

/** 筛选项变化：回到第 1 页再查（分页在后端做，页码必须重置） */
watch([filterProject, filterLocation], () => {
  pageNo.value = 1;
  if (configured.value) loadRecords();
});

const handlePageChange = (value: number) => {
  pageNo.value = value;
  loadRecords();
};

const handlePageSizeChange = (value: number) => {
  pageSize.value = value;
  pageNo.value = 1;
  loadRecords();
};

/** 立即同步：强制重新 list（绕过 60 秒缓存）并补录未知 key 的元数据 */
const handleSync = () => loadRecords({ refresh: true, backfill: true });

const resetFilters = () => {
  // 交给 watch 统一触发一次加载，避免这里再手动请求一次
  filterProject.value = '';
  filterLocation.value = '';
};

/** 切换送检状态：后端读-改-写整条 value，只动 inspected 字段 */
const handleToggleInspected = async (row: KVRecord, value: unknown) => {
  const target = Boolean(value);
  pendingKey.value = row.key;
  try {
    await setKVInspected(row.key, target);
    row.inspected = target;
    MessagePlugin.success(target ? '已标记为已送检' : '已标记为未送检');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    pendingKey.value = '';
  }
};

const openValue = async (key: string) => {
  currentKey.value = key;
  currentValue.value = '';
  valueEncoding.value = 'utf-8';
  valueVisible.value = true;
  valueLoading.value = true;
  try {
    const data = await getKVValue(key);
    currentValue.value = data.text;
    valueEncoding.value = data.encoding;
  } catch (err) {
    MessagePlugin.error((err as Error).message);
    valueVisible.value = false;
  } finally {
    valueLoading.value = false;
  }
};

const handleSaveValue = async () => {
  savingValue.value = true;
  try {
    await putKVValue(currentKey.value, currentValue.value);
    MessagePlugin.success('已写入 KV（全球生效最长约 60 秒）');
    valueVisible.value = false;
    await loadRecords();
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    savingValue.value = false;
  }
};

/** 删除后重新加载；若当前页被删空则回到上一页，避免停在空表 */
const reloadAfterDelete = async (deletedCount: number) => {
  if (records.value.length <= deletedCount && pageNo.value > 1) {
    pageNo.value -= 1;
  }
  await loadRecords();
};

const handleDeleteOne = async (key: string) => {
  try {
    await deleteKVValue(key);
    MessagePlugin.success('已删除');
    await reloadAfterDelete(1);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

const handleBulkDelete = async () => {
  if (selectedRowKeys.value.length === 0) {
    MessagePlugin.error('请先勾选要删除的记录');
    return;
  }
  const count = selectedRowKeys.value.length;
  try {
    await bulkDeleteKVValues([...selectedRowKeys.value]);
    MessagePlugin.success(`已删除 ${count} 条`);
    await reloadAfterDelete(count);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

onMounted(async () => {
  // 本页的下拉弹层限高只在本页生效（弹层挂在 body 下，只能靠 body 标记区分）
  document.body.classList.add(BODY_SCOPE_CLASS);
  // 只有进入本页才碰 KV：其它页面（工作台 / 小工具 / 设置）不加载记录
  await loadConfig();
  if (configured.value) {
    await loadRecords();
  } else {
    configPanels.value = ['cfg'];
  }
});

onBeforeUnmount(() => {
  document.body.classList.remove(BODY_SCOPE_CLASS);
});
</script>

<template>

  <div class="section-title">
    <span class="section-title__text">
      <!-- 标题即外链：新标签页打开混凝土试块到期提醒网站 -->
      <t-link :href="WORKER_SITE" target="_blank" theme="primary" class="testblocks__site-link">
        混凝土试块记录
        <LinkIcon />
      </t-link>
      <span class="section-title__sub">
        共 {{ total }} 条 · 按浇筑日期倒序<template v-if="syncedLabel">
          · 上次同步 {{ syncedLabel }}</template
        >
      </span>
    </span>
  </div>

  <!-- 连接配置：设置一次基本不动，收进折叠面板 -->
  <TCollapse v-model="configPanels" class="testblocks__config" :bordered="true">
    <TCollapsePanel value="cfg" :header="configHeader">
      <Field label="Account ID">
        <t-input v-model="accountId" placeholder="Cloudflare 账号 ID" style="max-width: 520px" />
      </Field>
      <Field label="Namespace ID">
        <t-input
          v-model="namespaceId"
          placeholder="KV 命名空间 ID（wrangler kv namespace create 返回的 id）"
          style="max-width: 520px"
        />
      </Field>
      <Field label="API Token">
        <t-input
          v-model="apiToken"
          type="password"
          :placeholder="
            tokenHint ? `已保存 ${tokenHint}，留空则不修改` : '需要 Workers KV Storage 编辑权限'
          "
          style="max-width: 520px"
        />
      </Field>
      <div class="form-hint">
        配置保存在本机 data/kv_config.json，不会上传；同一 key 每秒只能写 1
        次、免费额度每天 1000 次写。
      </div>
      <div class="process-form__actions">
        <t-button theme="primary" :loading="savingCfg" @click="handleSaveConfig">
          保存配置
        </t-button>
        <t-button
          variant="outline"
          :loading="testing"
          :disabled="!configured"
          @click="handleTest"
        >
          测试连接
        </t-button>
      </div>
    </TCollapsePanel>
  </TCollapse>

  <div class="section-title" style="margin-top: 16px">
    <span class="section-title__text">
      筛选
      <span class="section-title__sub">项目 / 浇筑部位</span>
    </span>
    <t-space :size="8">
      <t-select
        v-model="filterProject"
        :options="projectOptions"
        placeholder="全部项目"
        clearable
        filterable
        style="width: 180px"
      />
      <t-select
        v-model="filterLocation"
        :options="locationOptions"
        placeholder="全部浇筑部位"
        clearable
        filterable
        style="width: 220px"
      />
      <t-button variant="outline" @click="resetFilters">重置</t-button>
      <t-button variant="outline" :loading="loading" @click="handleSync">立即同步</t-button>
      <t-button
        variant="outline"
        theme="danger"
        :disabled="selectedRowKeys.length === 0"
        @click="handleBulkDelete"
      >
        删除所选
      </t-button>
    </t-space>
  </div>

  <t-alert
    v-if="configured && unknownCount > 0"
    theme="info"
    class="testblocks__notice"
    :message="`KV 中还有 ${unknownCount} 条记录未收录到本地索引，暂时不显示。点「立即同步」补齐（会读取这些记录，消耗同等数量的读额度）。`"
  />

  <div v-if="!configured" class="empty-tip">
    尚未配置 Cloudflare KV，请展开上方「连接配置」填写 Account ID / Namespace ID / API
    Token。
  </div>
  <t-table
    v-else
    row-key="key"
    size="small"
    hover
    bordered
    :data="records"
    :columns="columns"
    :max-height="TABLE_MAX_HEIGHT"
    :selected-row-keys="selectedRowKeys"
    :loading="loading"
    empty="暂无记录"
    @select-change="(value: Array<string | number>) => (selectedRowKeys = value.map(String))"
  >
    <template #inspected="{ row }">
      <!-- on = 已送检，off = 未送检；切换后立即写回 KV -->
      <t-switch
        :model-value="row.inspected"
        :loading="pendingKey === row.key"
        :label="['已送检', '未送检']"
        @change="(value: unknown) => handleToggleInspected(row, value)"
      />
    </template>
    <template #op="{ row }">
      <t-space :size="4">
        <t-button variant="text" size="small" @click="openValue(row.key)">编辑</t-button>
        <t-popconfirm content="确认删除该记录？" @confirm="handleDeleteOne(row.key)">
          <t-button variant="text" size="small" theme="danger">删除</t-button>
        </t-popconfirm>
      </t-space>
    </template>
    <template #project="{ row }">
      <span>{{ row.project || '—' }}</span>
      <span v-if="row.error" class="kv-row__error">（{{ row.error }}）</span>
    </template>
  </t-table>

  <div v-if="configured && total > 0" class="testblocks__pager">
    <t-pagination
      :current="pageNo"
      :page-size="pageSize"
      :total="total"
      :page-size-options="PAGE_SIZE_OPTIONS"
      show-page-size
      @current-change="handlePageChange"
      @page-size-change="handlePageSizeChange"
    />
  </div>

  <t-dialog v-model:visible="valueVisible" :header="`KV 值 · ${currentKey}`" :width="720">
    <t-loading :loading="valueLoading">
      <t-textarea
        v-model="currentValue"
        :autosize="{ minRows: 8, maxRows: 20 }"
        :placeholder="valueEncoding === 'base64' ? '二进制内容（base64），不建议直接编辑' : ''"
      />
    </t-loading>
    <div class="form-hint">
      修改后写入会覆盖原值；KV 为最终一致，Worker 侧最长约 60 秒后读到新值。
    </div>
    <template #footer>
      <t-space>
        <t-button variant="outline" @click="valueVisible = false">取消</t-button>
        <t-button theme="primary" :loading="savingValue" @click="handleSaveValue">
          保存到 KV
        </t-button>
      </t-space>
    </template>
  </t-dialog>
</template>

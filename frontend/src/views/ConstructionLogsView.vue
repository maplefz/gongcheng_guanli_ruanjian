<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import {
  InputAdornment as TInputAdornment,
  MessagePlugin,
  Select as TSelect,
  Textarea as TTextarea,
} from 'tdesign-vue-next';

import {
  getConstructionLog,
  listConstructionLogDates,
  saveConstructionLog,
} from '../api/constructionLogs';
import DateInput from '../components/DateInput.vue';
import { useProjectNavigation } from '../composables/useProjectNavigation';
import { useProjectStore } from '../stores/project';
import type { ConstructionLog, ConstructionLogDraft } from '../types';

/**
 * 施工日志：按「项目 + 日期」记录，一天一条。
 * - 数据全部按项目隔离：切项目重新拉「已记录日期」和当天内容；
 * - 切日期立即读取该天内容；
 */
const projectStore = useProjectStore();
const { effectiveProjectId } = useProjectNavigation();

const projectName = computed(
  () =>
    projectStore.current?.name ??
    projectStore.projects.find((item) => item.id === effectiveProjectId.value)?.name ??
    '',
);

const DEFAULT_WEATHER = '晴';
const WEATHER_OPTIONS = ['晴', '阴', '多云', '雨', '雪', '雨夹雪'].map((item) => ({
  label: item,
  value: item,
}));

const WEEKDAYS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
const pad = (n: number) => String(n).padStart(2, '0');
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};
const formatTime = (value: string | null) =>
  value ? value.replace('T', ' ').slice(0, 16) : '';

const emptyDraft = (): ConstructionLogDraft => ({
  weather: DEFAULT_WEATHER,
  temp_max: '',
  temp_min: '',
  production: '',
  quality_safety: '',
  materials: '',
});

const form = reactive<ConstructionLogDraft>(emptyDraft());
const selectedDate = ref<string | null>(today());
const loggedDates = ref<string[]>([]);
const loading = ref(false);
const saving = ref(false);
const lastSaved = ref('');

const weekdayText = computed(() => {
  const day = selectedDate.value;
  if (!day) return '';
  const [year, month, date] = day.split('-').map(Number);
  if (!year || !month || !date) return '';
  return WEEKDAYS[new Date(year, month - 1, date).getDay()] ?? '';
});

const applyLog = (log: ConstructionLog | null) => {
  Object.assign(form, {
    weather: log?.weather || DEFAULT_WEATHER,
    temp_max: log?.temp_max ?? '',
    temp_min: log?.temp_min ?? '',
    production: log?.production ?? '',
    quality_safety: log?.quality_safety ?? '',
    materials: log?.materials ?? '',
  });
  lastSaved.value = log ? formatTime(log.updated_at) : '';
};

/** 快速切换日期时，只允许最后一次请求写入表单。 */
let logRequestSeq = 0;

const loadDates = async (projectId: number) => {
  try {
    loggedDates.value = await listConstructionLogDates(projectId);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

const loadLog = async (projectId: number, day: string | null) => {
  const seq = ++logRequestSeq;
  if (!day) {
    applyLog(null);
    return;
  }
  loading.value = true;
  try {
    const log = await getConstructionLog(projectId, day);
    if (seq !== logRequestSeq) return;
    applyLog(log);
  } catch (err) {
    if (seq === logRequestSeq) MessagePlugin.error((err as Error).message);
  } finally {
    if (seq === logRequestSeq) loading.value = false;
  }
};

const handleDateChange = (value: string | null) => {
  selectedDate.value = value;
};

const save = async () => {
  const pid = effectiveProjectId.value;
  const day = selectedDate.value;
  if (!pid || !day) return;
  saving.value = true;
  try {
    const saved = await saveConstructionLog({
      project_id: pid,
      log_date: day,
      weather: form.weather,
      temp_max: form.temp_max,
      temp_min: form.temp_min,
      production: form.production,
      quality_safety: form.quality_safety,
      materials: form.materials,
    });
    const dates = new Set(loggedDates.value);
    if (saved) {
      dates.add(day);
      lastSaved.value = formatTime(saved.updated_at);
    } else {
      dates.delete(day);
      lastSaved.value = '';
    }
    loggedDates.value = Array.from(dates).sort();
    MessagePlugin.success(saved ? `已保存 ${day} 的施工日志` : '内容为空，已清除该日施工日志');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    saving.value = false;
  }
};

// 项目切换：清空表单 → 重新拉蓝点日期 + 当前选中日期的内容
watch(
  effectiveProjectId,
  async (projectId) => {
    logRequestSeq += 1;
    loggedDates.value = [];
    lastSaved.value = '';
    applyLog(null);
    if (projectId === null) return;
    await Promise.all([loadDates(projectId), loadLog(projectId, selectedDate.value)]);
  },
  { immediate: true },
);

// 日期切换：读取该天内容
watch(selectedDate, (day) => {
  const pid = effectiveProjectId.value;
  if (pid === null) return;
  void loadLog(pid, day);
});
</script>

<template>
  <section class="construction-logs-page">
    <h3 class="section-title">
      <span class="section-title__text">施工日志</span>
      <span v-if="projectName" class="construction-logs-page__scope">
        当前项目：{{ projectName }}
      </span>
    </h3>

    <div class="log-head">
      <div class="log-head__date">
        <span class="log-head__label">日期</span>
        <div class="log-head__picker">
          <DateInput
            :value="selectedDate"
            :marks="loggedDates"
            placeholder="选择日期"
            @change="handleDateChange"
          />
        </div>
        <span class="log-head__weekday">{{ weekdayText }}</span>
        <span v-if="loading" class="log-head__status">读取中…</span>
      </div>

      <div class="log-weather">
        <TInputAdornment class="log-weather__item" prepend="天气：">
          <TSelect
            v-model="form.weather"
            :options="WEATHER_OPTIONS"
            placeholder="请选择天气"
          />
        </TInputAdornment>
        <TInputAdornment class="log-weather__item" prepend="最高气温：">
          <t-input v-model="form.temp_max" placeholder="请输入最高气温" />
        </TInputAdornment>
        <TInputAdornment class="log-weather__item" prepend="最低气温：">
          <t-input v-model="form.temp_min" placeholder="请输入最低气温" />
        </TInputAdornment>
      </div>
    </div>

    <div class="log-field">
      <span class="log-field__label">
        生产情况记录：(部位项目、机械作业、班组工作，生产存在问题等)
      </span>
      <TTextarea
        v-model="form.production"
        :autosize="{ minRows: 4, maxRows: 12 }"
        placeholder="请输入生产情况记录"
      />
    </div>

    <div class="log-field">
      <span class="log-field__label">
        技术质量安全工作：(技术质量安全活动，技术质量安全问题、检查评定验收等)
      </span>
      <TTextarea
        v-model="form.quality_safety"
        :autosize="{ minRows: 4, maxRows: 12 }"
        placeholder="请输入技术质量安全工作记录"
      />
    </div>

    <div class="log-field">
      <span class="log-field__label">材料、构配件进场记录</span>
      <TTextarea
        v-model="form.materials"
        :autosize="{ minRows: 4, maxRows: 12 }"
        placeholder="请输入材料、构配件进场记录"
      />
    </div>

    <div class="log-actions">
      <t-button
        theme="primary"
        :loading="saving"
        :disabled="!effectiveProjectId || !selectedDate"
        @click="save"
      >
        保存
      </t-button>
      <span v-if="lastSaved" class="log-actions__hint">上次保存：{{ lastSaved }}</span>
    </div>
  </section>
</template>

<style scoped>
.construction-logs-page {
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-width: 1000px;
}

.construction-logs-page__scope {
  font-size: 12px;
  font-weight: 400;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.log-head {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  background: var(--td-bg-color-container, #fff);
  border: 1px solid var(--td-component-border, #dcdcdc);
  border-radius: 4px;
}

.log-head__date {
  display: flex;
  align-items: center;
  gap: 10px;
}

.log-head__label {
  flex: 0 0 36px;
  font-size: 13px;
  color: var(--td-text-color-secondary, rgba(0, 0, 0, 0.6));
}

.log-head__picker {
  width: 190px;
}

.log-head__weekday {
  font-size: 13px;
  font-weight: 500;
}

.log-head__status {
  font-size: 12px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.log-weather {
  display: flex;
  gap: 12px;
}

.log-weather__item {
  flex: 1;
  min-width: 0;
}

.log-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.log-field__label {
  font-size: 13px;
  font-weight: 500;
  line-height: 1.6;
}

.log-actions {
  display: flex;
  align-items: center;
  gap: 14px;
  padding-top: 4px;
}

.log-actions__hint {
  font-size: 12px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}
</style>

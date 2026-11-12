<template>
  <t-dialog
    :visible="visible"
    :header="dialogTitle"
    :width="700"
    :top="50"
    :close-on-overlay-click="false"
    @close="emit('close')"
  >
    <Field label="部位类型" :hint="DOC_TYPE_HINT">
      <t-cascader
        style="width: 100%"
        clearable
        :options="docTypes"
        :value="docType || undefined"
        placeholder="请选择部位类型"
        @change="(v: unknown) => (docType = normalizeDocType(v))"
      />
    </Field>

    <div v-if="loading" class="form-hint">正在加载表单…</div>

    <template v-if="detail">
      <div class="form-hint" style="margin-top: 8px">
        将生成 {{ detail.documents.length }} 份文档：{{
          detail.documents.map((doc) => `${doc.name}（${doc.kind}）`).join('、')
        }}
      </div>

      <div class="doc-gen__form" style="margin-top: 12px">
        <div v-for="group in sections" :key="group.title || '_default'" class="doc-gen__section">
          <div v-if="group.title || group.note" class="doc-gen__section-head">
            <span class="doc-gen__section-title">{{ group.title }}</span>
            <span v-if="group.note" class="doc-gen__section-note">{{ group.note }}</span>
          </div>

          <template v-for="field in group.fields" :key="field.key">
            <!-- 单行输入：标签做成 prepend 前缀，提示图标放在输入框右侧 -->
            <div v-if="isInlineInput(field)" class="doc-gen__line">
              <div
                class="doc-gen__line-control"
                :class="{ 'doc-gen__line-control--wide': field.type === 'measure' }"
              >
                <t-input-adornment :prepend="prependText(field)">
                  <t-input
                    :value="asText(formValues[field.key])"
                    :placeholder="field.placeholder || '请输入'"
                    :inputmode="field.type === 'measure' || field.type === 'number' ? 'decimal' : undefined"
                    clearable
                    @change="(v: unknown) => setFieldValue(field.key, String(v))"
                  />
                </t-input-adornment>
                <t-select
                  v-if="field.type === 'measure'"
                  class="doc-gen__unit"
                  :value="asText(formValues[unitKey(field)])"
                  :options="unitOptions(field)"
                  @change="(v: unknown) => setFieldValue(unitKey(field), String(v))"
                />
              </div>
              <t-tooltip
                v-if="field.popup || field.help"
                placement="bottom"
                theme="light"
                :show-arrow="false"
                :content="field.popup || field.help"
                :overlay-style="{ maxWidth: '280px' }"
              >
                <component :is="InfoCircleIcon" class="field__hint-icon" />
              </t-tooltip>
            </div>

            <Field
              v-else
              :label="field.unit ? `${field.label}（${field.unit}）` : field.label"
              :hint="field.popup || field.help"
              :inline="field.type !== 'textarea'"
              :control-width="controlWidth(field)"
              style="margin-bottom: 10px"
            >
              <t-textarea
                v-if="field.type === 'textarea'"
                :value="asText(formValues[field.key])"
                :placeholder="field.placeholder || '请输入'"
                :autosize="{ minRows: 2, maxRows: 5 }"
                @change="(v: unknown) => setFieldValue(field.key, String(v))"
              />
              <DateInput
                v-else-if="field.type === 'date'"
                :value="asNullableDate(formValues[field.key])"
                @change="(v: string | null) => setFieldValue(field.key, v)"
              />
              <t-select
                v-else-if="field.type === 'select'"
                :value="asString(formValues[field.key])"
                :options="field.options ?? []"
                @change="(v: unknown) => setFieldValue(field.key, v)"
              />
              <t-switch
                v-else-if="field.type === 'boolean'"
                :value="asBoolean(formValues[field.key])"
                @change="(v: unknown) => setFieldValue(field.key, Boolean(v))"
              />
              <div v-else-if="field.type === 'radio'" class="doc-gen__radio">
                <t-radio
                  v-for="option in field.options ?? []"
                  :key="option.value"
                  :checked="asText(formValues[field.key]) === option.value"
                  :allow-uncheck="field.allow_uncheck !== false"
                  @click="() => toggleRadio(field, option.value)"
                >
                  {{ option.label }}
                </t-radio>
              </div>
            </Field>
          </template>
        </div>
      </div>
    </template>

    <div class="doc-gen__export">
      <span class="field__label">
        导出方式
        <t-tooltip
          placement="bottom"
          theme="light"
          :show-arrow="false"
          :content="EXPORT_HINT"
          :overlay-style="{ maxWidth: '280px' }"
        >
          <component :is="InfoCircleIcon" class="field__hint-icon" />
        </t-tooltip>
      </span>
      <t-switch
        :value="merge"
        :label="['合并导出', '打包ZIP']"
        @change="(v: unknown) => (merge = Boolean(v))"
      />
    </div>

    <template #footer>
      <t-space>
        <t-button variant="outline" @click="emit('close')">取消</t-button>
        <t-button theme="primary" :loading="submitting" @click="handleGenerate">生成</t-button>
      </t-space>
    </template>
  </t-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import { generateDoc, getDocType, listDocTypes } from '../api/docGen';
import type { DocFormField, DocTypeDetail, DocTypeNode } from '../types';
import DateInput from './DateInput.vue';
import Field from './Field.vue';
import { icons } from './icons';

const props = defineProps<{ visible: boolean; cellId: number; locationDetail: string }>();
const emit = defineEmits<{ close: [] }>();

const InfoCircleIcon = icons.infoCircle;
/** 非动态字段的固定填写提示（动态字段的提示来自规则文件的 field.help）。 */
const DOC_TYPE_HINT = '部位类型来自后端 rules/ 目录下的规则文件，新增模板后这里会自动出现选项。';
const EXPORT_HINT =
  '「合并导出」把多份 Word 合并为一个文件；产物含 Excel 时无法合并，会自动降级为打包 ZIP。';

const docTypes = ref<DocTypeNode[]>([]);
const docType = ref('');
const detail = ref<DocTypeDetail | null>(null);

/** 标题带上当前部位（工序），避免在多个部位间切换时搞混；部位为空时只显示标题。 */
const dialogTitle = computed(() => {
  const location = props.locationDetail.trim();
  return location ? `生成工序资料 - ${location}` : '生成工序资料';
});
const formValues = ref<Record<string, unknown>>({});
const merge = ref(true);
const loading = ref(false);
const submitting = ref(false);

/**
 * Cascader 单选模式下 onChange 返回选中叶子节点的值（string），
 * 多选模式才是数组；这里统一归一化成 doc_type 字符串。
 */
const normalizeDocType = (value: unknown): string => {
  if (Array.isArray(value)) {
    const last = value[value.length - 1];
    return typeof last === 'string' ? last : '';
  }
  return typeof value === 'string' ? value : '';
};

const asText = (value: unknown): string => String(value ?? '');
const asNullableDate = (value: unknown): string | null =>
  typeof value === 'string' && value ? value : null;
const asString = (value: unknown): string | undefined =>
  typeof value === 'string' ? value : undefined;
const asBoolean = (value: unknown): boolean => Boolean(value);

/** 单行输入（数值 / 文本 / 数值+单位）：标签做成 input 的 prepend 前缀。 */
const isInlineInput = (field: DocFormField): boolean =>
  field.type === 'number' || field.type === 'text' || field.type === 'measure';

const prependText = (field: DocFormField): string =>
  `${field.label}${field.unit ? `（${field.unit}）` : ''}：`;

const setFieldValue = (key: string, value: unknown) => {
  formValues.value = { ...formValues.value, [key]: value };
};

/** 计量的单位选项：yaml 可用 unit_options 覆盖，默认 m / m² / m³ / t / 个 / 自定义。 */
const DEFAULT_UNIT_OPTIONS = ['m', 'm²', 'm³', 't', '个', '自定义'];
/** 单位下拉的全局默认值（yaml 的 default_unit 可覆盖）。 */
const DEFAULT_UNIT = 'm³';

const unitKey = (field: DocFormField): string => `${field.key}_unit`;
const unitOptions = (field: DocFormField) =>
  (field.unit_options?.length ? field.unit_options : DEFAULT_UNIT_OPTIONS).map((unit) => ({
    label: unit,
    value: unit,
  }));

/** 数字 / 日期 / 下拉 180px；文本与多行文本占满剩余整行；单选按内容宽度。 */
const controlWidth = (field: DocFormField): string => {
  if (field.type === 'text' || field.type === 'textarea') return '100%';
  if (field.type === 'radio' || field.type === 'measure') return 'auto';
  return '180px';
};

/** 单选再次点击同一项时取消勾选（有/无结构要求这类「不勾选 = 另一种」的开关）。 */
const toggleRadio = (field: DocFormField, value: string) => {
  const current = asText(formValues.value[field.key]);
  const allowUncheck = field.allow_uncheck !== false;
  setFieldValue(field.key, current === value && allowUncheck ? '' : value);
};

/**
 * 按连续的 section 把字段分组：同 section 的字段归到一组，
 * 组标题（section）+ 小字说明（note）只渲染一次，顺序与 YAML 完全一致。
 */
const sections = computed(() => {
  const groups: { title: string; note: string; fields: DocFormField[] }[] = [];
  for (const field of detail.value?.form_fields ?? []) {
    const title = field.section ?? '';
    const last = groups[groups.length - 1];
    if (last && last.title === title) {
      last.fields.push(field);
      if (!last.note && field.note) last.note = field.note;
    } else {
      groups.push({ title, note: field.note ?? '', fields: [field] });
    }
  }
  return groups;
});

// 每次打开对话框都重新拉取，天然拿到最新的模板清单（对应 React 的 [visible] 副作用）
watch(
  () => props.visible,
  (visible) => {
    if (!visible) return;
    docType.value = '';
    detail.value = null;
    formValues.value = {};
    merge.value = true;
    listDocTypes()
      .then((data) => {
        docTypes.value = data;
      })
      .catch((err) => MessagePlugin.error((err as Error).message));
  },
);

// 选中部位类型后拉取该规则的 form_fields，并按默认值初始化表单
watch([() => props.visible, docType], ([visible, type], _prev, onCleanup) => {
  if (!visible || !type) {
    detail.value = null;
    return;
  }
  let cancelled = false;
  loading.value = true;
  getDocType(type)
    .then((data) => {
      if (cancelled) return;
      detail.value = data;
      const initial: Record<string, unknown> = {};
      data.form_fields.forEach((field) => {
        // 一律不预填：窗口打开时全部为空，用户不填 = 该项不生成
        initial[field.key] = field.type === 'boolean' ? false : '';
        // 单位下拉不参与「不预填」：默认选全局 m³（yaml 可覆盖）
        if (field.type === 'measure') {
          initial[unitKey(field)] = field.default_unit || DEFAULT_UNIT;
        }
      });
      formValues.value = initial;
    })
    .catch((err) => MessagePlugin.error((err as Error).message))
    .finally(() => {
      if (!cancelled) loading.value = false;
    });
  onCleanup(() => {
    cancelled = true;
  });
});

const handleGenerate = async () => {
  if (!detail.value) {
    MessagePlugin.error('请先选择部位类型');
    return;
  }
  const location = props.locationDetail.trim();
  if (!location) {
    MessagePlugin.error('请先在本表单填写「部位」，再生成工序资料');
    return;
  }
  submitting.value = true;
  try {
    const { degraded } = await generateDoc({
      cell_id: props.cellId,
      location_detail: location,
      doc_type: detail.value.doc_type,
      form_values: formValues.value,
      merge: merge.value,
    });
    if (degraded) {
      MessagePlugin.warning('产物中有 Excel 文件，无法合并为单个 Word，已自动改为打包 ZIP');
    } else {
      MessagePlugin.success('工序资料已生成，开始下载');
    }
    emit('close');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    submitting.value = false;
  }
};
</script>

<style scoped>
.doc-gen__section + .doc-gen__section {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px dashed var(--td-component-stroke);
}

.doc-gen__section-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 10px;
}

.doc-gen__section-title {
  flex: none;
  font-weight: 600;
  font-size: 14px;
  color: var(--td-text-color-primary);
}

/* 小字说明放在标题右侧，压缩窗口纵向长度 */
.doc-gen__section-note {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--td-text-color-placeholder);
  white-space: pre-line;
  text-align: right;
}

.doc-gen__radio {
  display: flex;
  gap: 16px;
  align-items: center;
  min-height: 32px;
}

/* 数值 + 单位：输入框占主宽度，单位下拉固定在右侧 */
.doc-gen__line {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
}

.doc-gen__line-control {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 400px; /* 输入框宽度 */
}

/* 带单位下拉时整体加宽，否则 input 会被压窄 */
.doc-gen__line-control--wide {
  width: 430px;
}

.doc-gen__line :deep(.t-input-adornment) {
  flex: 1;
  min-width: 0;
}

.doc-gen__unit {
  flex: none;
  width: 96px;
}

/* 数字框隐藏 ± 步进按钮，直接键入数值。
   TDesign 的 .t-input-number 本身有 0 24px 的左右内边距（给绝对定位的按钮留位），
   按钮隐藏后必须一起清掉，否则输入区会比设定宽度少 48px。 */
.doc-gen__form :deep(.t-input-number) {
  padding: 0;
}

.doc-gen__form :deep(.t-input-number__decrease),
.doc-gen__form :deep(.t-input-number__increase) {
  display: none;
}

.doc-gen__form :deep(.t-input-number .t-input__wrap) {
  flex: 1;
  min-width: 0;
}
</style>

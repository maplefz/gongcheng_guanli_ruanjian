import { computed, ref, watch } from 'vue';
import type { Ref } from 'vue';

export interface ApiState<T> {
  data: Ref<T>;
  loading: Ref<boolean>;
  /** 当前 deps 对应的数据是否已经取到。用于区分「数据还没到」和「数据到了但为空」。 */
  loaded: Ref<boolean>;
  error: Ref<string | null>;
  reload: () => void;
}

/**
 * 轻量服务端状态：loader 在 deps 变化或调用 reload() 时重新执行。
 *
 * 对应 React 版 hooks/useApi.ts 的行为基准，签名见 PRD §9.2：
 * - deps 用 thunk（`() => unknown[]`）传入，内部序列化成请求 key；
 * - loaded 以「本次请求的 key」判断，避免把上一轮的旧数据误判成已到达；
 * - options.key 为未来映射 vue-query 的 queryKey 预留。
 */
export function useApi<T>(
  loader: () => Promise<T>,
  initial: T,
  deps: () => unknown[] = () => [],
  options?: { key?: string; resetOnChange?: boolean },
): ApiState<T> {
  const data = ref(initial) as unknown as Ref<T>;
  const loading = ref(false);
  const error = ref<string | null>(null);
  const loadedKey = ref<string | null>(null);
  const tick = ref(0);

  // deps 变化后 data 仍是上一轮的旧值，所以用「本次请求的 key」来判断数据是否对得上。
  const requestKey = computed(() => JSON.stringify([...deps(), tick.value]));

  watch(
    requestKey,
    async (key, _previous, onCleanup) => {
      let alive = true;
      onCleanup(() => {
        alive = false;
      });
      loading.value = true;
      error.value = null;
      // 层级数据（单位/分部/单元/工序）切换时先清空旧值，
      // 否则上一个项目/单元的列表会短暂显示在新选中项下面（数据串台）。
      if (options?.resetOnChange) data.value = initial;
      try {
        const result = await loader();
        if (alive) {
          data.value = result;
          // 只有成功才把本次 key 记为「已到达」。
          // 若请求失败也标记已加载，上层的「失效链接回落」会把网络错误误判成 id 不存在，
          // 从而把用户从深链强行踢回上一级。
          loadedKey.value = key;
        }
      } catch (err) {
        if (alive) error.value = (err as Error).message;
      } finally {
        if (alive) loading.value = false;
      }
    },
    { immediate: true },
  );

  const reload = () => {
    tick.value += 1;
  };

  const loaded = computed(() => loadedKey.value === requestKey.value);

  return { data, loading, loaded, error, reload };
}

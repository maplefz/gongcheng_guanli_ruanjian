import { defineStore } from 'pinia';
import { computed, ref } from 'vue';

import {
  createProject as createProjectApi,
  deleteProject as deleteProjectApi,
  getProject,
  listProjects,
  setProjectDefault,
  updateProject,
} from '../api/projects';
import type { Project, ProjectListItem } from '../types';

/**
 * 项目域的跨组件共享状态：项目列表 + 当前项目详情 + 项目 CRUD。
 *
 * 注意：**不保存 currentId**——「当前项目」由 URL 派生（见 PRD §8.2），
 * 这里只缓存请求结果，避免出现「列表刷新把刚新建的项目重置掉」的旧问题。
 */
export const useProjectStore = defineStore('project', () => {
  const projects = ref<ProjectListItem[]>([]);
  const loading = ref(false);
  const error = ref<string | null>(null);

  const current = ref<Project | null>(null);
  const currentLoading = ref(false);
  const currentError = ref<string | null>(null);

  /** 拉取项目列表；失败时把错误消息留在 error 上，供侧栏提示。 */
  let inflight: Promise<void> | null = null;
  const loadProjects = async () => {
    // 顶栏与布局可能同时触发加载（启动时要判断默认项目），同一时刻只发一次请求
    if (inflight) return inflight;
    inflight = (async () => {
      loading.value = true;
      error.value = null;
      try {
        projects.value = await listProjects();
      } catch (err) {
        error.value = (err as Error).message;
      } finally {
        loading.value = false;
        inflight = null;
      }
    })();
    return inflight;
  };

  /** 拉取项目详情；id 为 null（无项目 / 已删空）时直接清空。 */
  const loadProject = async (id: number | null) => {
    if (id === null) {
      current.value = null;
      currentError.value = null;
      currentLoading.value = false;
      return;
    }
    currentLoading.value = true;
    currentError.value = null;
    try {
      current.value = await getProject(id);
    } catch (err) {
      current.value = null;
      currentError.value = (err as Error).message;
    } finally {
      currentLoading.value = false;
    }
  };

  const createProject = (payload: { name: string; engineering_name?: string }) =>
    createProjectApi(payload);

  const renameProject = (id: number, name: string) => updateProject(id, { name });

  const removeProject = (id: number) => deleteProjectApi(id);

  /** 默认项目：软件启动时自动打开的项目（没设置过则为 null）。 */
  const defaultProject = computed(() => projects.value.find((item) => item.is_default) ?? null);

  /** 切换「默认项目」；成功后就地刷新列表，保证三页顶栏的标签状态一致。 */
  const setDefaultProject = async (id: number, isDefault: boolean) => {
    const updated = await setProjectDefault(id, isDefault);
    projects.value = projects.value.map((item) => ({
      ...item,
      is_default: item.id === updated.id ? updated.is_default : false,
    }));
    if (current.value?.id === updated.id) {
      current.value = { ...current.value, is_default: updated.is_default };
    }
  };

  const reset = () => {
    projects.value = [];
    current.value = null;
    error.value = null;
    currentError.value = null;
  };

  return {
    projects,
    loading,
    error,
    current,
    currentLoading,
    currentError,
    loadProjects,
    loadProject,
    createProject,
    renameProject,
    removeProject,
    defaultProject,
    setDefaultProject,
    reset,
  };
});

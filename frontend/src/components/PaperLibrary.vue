<script setup lang="ts">
import {computed, onBeforeUnmount, onMounted, ref} from 'vue'
import {ElMessage, ElMessageBox} from 'element-plus'
import {Delete, Document, Files, Link, Search, Upload} from '@element-plus/icons-vue'
import {
  DeletePaper,
  GetPaperDetail,
  GetPapers,
  ImportPaperUrl,
  UploadPaper,
  type Paper,
  type PaperDetail,
} from '@/request/api'
import {useUserstore} from '@/store/user'

const userStore = useUserstore()
const papers = ref<Paper[]>([])
const paperTotal = ref(0)
const selectedPaper = ref<PaperDetail | null>(null)
const loading = ref(false)
const detailLoading = ref(false)
const keyword = ref('')
const uploading = ref(false)
const importingUrl = ref(false)
const deletingPaper = ref(false)
const importUrl = ref('')
const layoutRef = ref<HTMLElement | null>(null)
const librarySplitPercent = ref(34)
const resizingLibrary = ref(false)

const libraryGridStyle = computed(() => ({
  '--library-left': `${librarySplitPercent.value}%`,
}))

const canDeletePaper = computed(() => userStore.isSuperuser)

const filteredPapers = computed(() => {
  const text = keyword.value.trim().toLowerCase()
  if (!text) return papers.value
  return papers.value.filter((paper) => [
    paper.title,
    paper.abstract,
    paper.keywords,
    paper.authors,
    paper.source_filename,
  ].some((value) => (value || '').toLowerCase().includes(text)))
})

function sourceLabel(paper: Paper) {
  if (paper.arxiv_id || paper.source_url.includes('arxiv.org')) return '打开 arXiv'
  return '打开网址'
}

function localFileLabel(paper: Paper) {
  const type = paper.document_type?.toUpperCase() || '原文'
  return `打开 ${type}`
}

async function loadPapers() {
  loading.value = true
  try {
    const response = await GetPapers({limit: 5000})
    papers.value = response.papers
    paperTotal.value = response.total
    if (papers.value.length && !selectedPaper.value) {
      await openPaper(papers.value[0].id)
    }
  } catch (error) {
    ElMessage.error('论文库加载失败')
  } finally {
    loading.value = false
  }
}

async function openPaper(paperId: number) {
  detailLoading.value = true
  try {
    selectedPaper.value = await GetPaperDetail(paperId)
  } catch (error) {
    ElMessage.error('论文详情加载失败')
  } finally {
    detailLoading.value = false
  }
}

async function openOriginalFile() {
  if (!selectedPaper.value) return
  try {
    const response = await fetch(`/api/papers/${selectedPaper.value.id}/file`, {
      headers: userStore.token ? {Authorization: `Bearer ${userStore.token}`} : {},
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    window.open(url, '_blank')
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (error) {
    ElMessage.error('原文打开失败')
  }
}

async function deleteSelectedPaper() {
  if (!selectedPaper.value || deletingPaper.value) return
  if (!canDeletePaper.value) {
    ElMessage.warning('只有管理员可以删除论文')
    return
  }
  const paper = selectedPaper.value
  try {
    await ElMessageBox.confirm(
        `确定要删除《${paper.title}》吗？该操作会同步删除数据库记录和向量索引。`,
        '删除论文',
        {
          confirmButtonText: '删除',
          cancelButtonText: '取消',
          type: 'warning',
          confirmButtonClass: 'el-button--danger',
        },
    )
  } catch (error) {
    return
  }

  deletingPaper.value = true
  try {
    const response = await DeletePaper(paper.id)
    ElMessage.success('论文已删除')
    selectedPaper.value = null
    paperTotal.value = response.total
    await loadPapers()
  } catch (error) {
    ElMessage.error('论文删除失败，请确认业务层和算法层已启动')
  } finally {
    deletingPaper.value = false
  }
}

async function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const lowerName = file.name.toLowerCase()
  if (!lowerName.endsWith('.pdf') && !lowerName.endsWith('.docx')) {
    ElMessage.error('请上传 PDF 或 DOCX 文件')
    input.value = ''
    return
  }
  uploading.value = true
  try {
    const paper = await UploadPaper(file)
    ElMessage.success(`已入库：${paper.title}`)
    selectedPaper.value = null
    await loadPapers()
    await openPaper(paper.id)
  } catch (error) {
    ElMessage.error('论文入库失败，请检查文档是否可提取文本')
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function importFromUrl() {
  const url = importUrl.value.trim()
  if (!url) {
    ElMessage.warning('请输入 arXiv、PDF 或 DOCX 链接')
    return
  }
  importingUrl.value = true
  try {
    const paper = await ImportPaperUrl(url)
    ElMessage.success(`已导入：${paper.title}`)
    importUrl.value = ''
    selectedPaper.value = null
    await loadPapers()
    await openPaper(paper.id)
  } catch (error) {
    ElMessage.error('链接导入失败，请确认链接可下载 PDF/DOCX')
  } finally {
    importingUrl.value = false
  }
}

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function stopLibraryResize() {
  resizingLibrary.value = false
  document.body.classList.remove('is-resizing-split')
  window.removeEventListener('pointermove', handleLibraryResize)
  window.removeEventListener('pointerup', stopLibraryResize)
}

function handleLibraryResize(event: PointerEvent) {
  const layout = layoutRef.value
  if (!layout) return
  const rect = layout.getBoundingClientRect()
  const next = ((event.clientX - rect.left) / rect.width) * 100
  librarySplitPercent.value = clamp(next, 24, 58)
}

function startLibraryResize(event: PointerEvent) {
  if (window.matchMedia('(max-width: 1100px)').matches) return
  event.preventDefault()
  resizingLibrary.value = true
  document.body.classList.add('is-resizing-split')
  window.addEventListener('pointermove', handleLibraryResize)
  window.addEventListener('pointerup', stopLibraryResize)
}

onMounted(loadPapers)
onBeforeUnmount(stopLibraryResize)
</script>

<template>
  <section class="library-page">
    <header class="library-header">
      <div>
        <h1>论文库</h1>
      </div>
      <div class="library-stats">
        <span><strong>{{ paperTotal }}</strong> 论文</span>
      </div>
    </header>

    <section class="ingest-panel">
      <div class="ingest-copy">
        <strong>论文入库</strong>
        <span>支持本地 PDF/DOCX 上传，也支持 arXiv、PDF 或 DOCX 直链导入。</span>
      </div>
      <label class="upload-zone">
        <el-icon><Upload /></el-icon>
        <span>{{ uploading ? '入库中' : '上传 PDF / DOCX' }}</span>
        <input
            :disabled="uploading"
            type="file"
            accept="application/pdf,.pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            @change="handleFileChange"
        >
      </label>
      <div class="import-box">
        <el-input
            v-model="importUrl"
            placeholder="粘贴 arXiv / PDF / DOCX 链接"
            @keydown.enter="importFromUrl"
        />
        <el-button :icon="Link" :loading="importingUrl" type="primary" @click="importFromUrl">
          导入
        </el-button>
      </div>
    </section>

    <div
        ref="layoutRef"
        :class="['library-layout', { resizing: resizingLibrary }]"
        :style="libraryGridStyle"
    >
      <section class="paper-index">
        <div class="search-row">
          <el-input
              v-model="keyword"
              :prefix-icon="Search"
              clearable
              placeholder="搜索标题、摘要、关键词或文件名"
          />
        </div>

        <div v-loading="loading" class="paper-list">
          <el-empty v-if="!filteredPapers.length" description="暂无论文" />
          <button
              v-for="paper in filteredPapers"
              :key="paper.id"
              :class="['paper-row', { active: selectedPaper?.id === paper.id }]"
              type="button"
              @click="openPaper(paper.id)"
          >
            <div class="paper-row-title">
              <el-icon><Document /></el-icon>
              <strong>{{ paper.title }}</strong>
            </div>
            <p>{{ paper.abstract || paper.source_filename }}</p>
            <div class="paper-tags">
              <span>{{ paper.document_type.toUpperCase() }}</span>
              <span v-if="paper.publish_year">{{ paper.publish_year }}</span>
              <span v-if="paper.arxiv_id">arXiv</span>
            </div>
          </button>
        </div>
      </section>

      <div
          class="layout-resizer"
          role="separator"
          aria-orientation="vertical"
          aria-label="调整论文列表和详情宽度"
          @pointerdown="startLibraryResize"
      ></div>

      <section class="paper-detail" v-loading="detailLoading">
        <el-empty v-if="!selectedPaper" description="选择论文查看详情" />
        <template v-else>
          <div class="detail-head">
            <div class="detail-icon">
              <el-icon><Files /></el-icon>
            </div>
            <div>
              <h2>{{ selectedPaper.title }}</h2>
              <p>{{ selectedPaper.source_filename }}</p>
            </div>
          </div>

          <div class="detail-actions">
            <el-button type="primary" @click="openOriginalFile">{{ localFileLabel(selectedPaper) }}</el-button>
            <el-button v-if="selectedPaper.source_url" tag="a" :href="selectedPaper.source_url" target="_blank">
              {{ sourceLabel(selectedPaper) }}
            </el-button>
            <el-button
                v-if="canDeletePaper"
                :icon="Delete"
                :loading="deletingPaper"
                type="danger"
                plain
                @click="deleteSelectedPaper"
            >
              删除论文
            </el-button>
          </div>

          <div class="meta-grid">
            <div>
              <span>类型</span>
              <strong>{{ selectedPaper.document_type.toUpperCase() }}</strong>
            </div>
            <div>
              <span>年份</span>
              <strong>{{ selectedPaper.publish_year || '-' }}</strong>
            </div>
            <div>
              <span>arXiv</span>
              <strong>{{ selectedPaper.arxiv_id || '-' }}</strong>
            </div>
          </div>

          <article class="abstract-block">
            <span>摘要</span>
            <p>{{ selectedPaper.abstract || '未抽取到摘要。' }}</p>
          </article>

          <article v-if="selectedPaper.keywords" class="abstract-block">
            <span>关键词</span>
            <p>{{ selectedPaper.keywords }}</p>
          </article>
        </template>
      </section>
    </div>
  </section>
</template>

<style scoped>
.library-page {
  min-height: calc(100vh - 70px);
  padding: 22px;
  background: #f4f6f7;
  color: #172128;
}

.library-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-end;
  margin-bottom: 16px;
}

h1,
h2,
p {
  margin: 0;
}

h1 {
  font-size: 30px;
  line-height: 1.18;
}

.library-stats {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.library-stats span {
  min-height: 34px;
  padding: 7px 11px;
  border: 1px solid #d9e0e5;
  border-radius: 999px;
  background: #fff;
  color: #667178;
  font-size: 13px;
}

.library-stats strong {
  color: #172128;
}

.ingest-panel {
  display: grid;
  grid-template-columns: minmax(180px, 1.1fr) minmax(190px, .8fr) minmax(260px, 1.4fr);
  gap: 12px;
  align-items: center;
  margin-bottom: 16px;
  padding: 14px;
  border: 1px solid #dce2e6;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 14px 34px rgb(25 33 40 / 6%);
}

.ingest-copy strong,
.ingest-copy span {
  display: block;
}

.ingest-copy strong {
  color: #172128;
  font-size: 16px;
}

.ingest-copy span {
  margin-top: 4px;
  color: #667178;
  font-size: 13px;
  line-height: 1.45;
}

.upload-zone {
  display: inline-flex;
  gap: 8px;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  padding: 0 14px;
  border: 1px dashed #aebbc1;
  border-radius: 14px;
  background: #f8faf9;
  color: #31424b;
  cursor: pointer;
  font-weight: 800;
}

.upload-zone input {
  display: none;
}

.import-box {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 88px;
  gap: 8px;
}

.library-layout {
  display: grid;
  grid-template-columns: var(--library-left, 34%) 10px minmax(0, 1fr);
  gap: 0;
  align-items: stretch;
  min-height: min(680px, calc(100vh - 240px));
}

:global(body.is-resizing-split) {
  cursor: col-resize;
  user-select: none;
}

.paper-index,
.paper-detail {
  min-width: 0;
  border: 1px solid #dce2e6;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 16px 38px rgb(25 33 40 / 7%);
}

.paper-index {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  padding: 14px;
  overflow: hidden;
}

.search-row {
  margin-bottom: 12px;
}

.paper-list {
  display: grid;
  align-content: start;
  gap: 9px;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  padding-right: 2px;
}

.paper-list::-webkit-scrollbar {
  width: 8px;
}

.paper-list::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: #c7d0d6;
}

.paper-row {
  display: block;
  width: 100%;
  min-width: 0;
  padding: 12px;
  border: 1px solid #e1e7ea;
  border-radius: 14px;
  background: #fbfcfb;
  color: #172128;
  cursor: pointer;
  text-align: left;
}

.paper-row.active,
.paper-row:hover {
  border-color: #c5d976;
  background: #f9fbf1;
}

.paper-row-title {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  gap: 8px;
  align-items: start;
  line-height: 1.35;
}

.paper-row-title strong {
  min-width: 0;
  overflow-wrap: anywhere;
}

.paper-row p {
  display: -webkit-box;
  margin-top: 8px;
  overflow: hidden;
  color: #667178;
  font-size: 13px;
  line-height: 1.55;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow-wrap: anywhere;
}

.paper-tags,
.chunk-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 9px;
}

.paper-tags span,
.chunk-meta span {
  min-height: 22px;
  padding: 3px 8px;
  border: 1px solid #dce2e6;
  border-radius: 999px;
  background: #fff;
  color: #6e797f;
  font-size: 12px;
}

.paper-detail {
  min-width: 0;
  padding: 18px;
  overflow: auto;
}

.layout-resizer {
  position: relative;
  cursor: col-resize;
  touch-action: none;
}

.layout-resizer::before {
  content: "";
  position: absolute;
  inset: 8px 3px;
  border-radius: 999px;
  background: #cfd8dd;
  transition: background 0.15s ease, inset 0.15s ease;
}

.layout-resizer:hover::before,
.library-layout.resizing .layout-resizer::before {
  inset: 6px 2px;
  background: #98ad32;
}

.detail-head {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}

.detail-icon {
  display: grid;
  width: 52px;
  height: 52px;
  place-items: center;
  border-radius: 16px;
  background: #f0f6dd;
  color: #516317;
  font-size: 26px;
}

h2 {
  font-size: 23px;
  line-height: 1.25;
}

.detail-head p {
  margin-top: 6px;
  color: #6a747b;
  overflow-wrap: anywhere;
}

.detail-actions {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-top: 16px;
}

.meta-grid div,
.abstract-block {
  border: 1px solid #e1e7ea;
  border-radius: 14px;
  background: #fbfcfb;
}

.meta-grid div {
  padding: 11px;
}

.meta-grid span,
.abstract-block span,
.section-title small {
  display: block;
  color: #77838a;
  font-size: 12px;
}

.meta-grid strong {
  display: block;
  margin-top: 5px;
  color: #172128;
  font-size: 15px;
}

.abstract-block {
  margin-top: 12px;
  padding: 13px;
}

.abstract-block p {
  margin-top: 7px;
  color: #344047;
  line-height: 1.65;
}

@media (max-width: 1100px) {
  .ingest-panel,
  .library-layout {
    grid-template-columns: 1fr;
  }

  .library-layout {
    display: grid;
    min-height: 0;
    gap: 16px;
  }

  .paper-index {
    max-height: 52vh;
  }

  .layout-resizer {
    display: none;
  }

  .meta-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .library-page {
    padding: 14px;
  }

  .library-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .library-stats {
    justify-content: flex-start;
  }

  .import-box {
    grid-template-columns: 1fr;
  }

  .meta-grid {
    grid-template-columns: 1fr;
  }
}
</style>

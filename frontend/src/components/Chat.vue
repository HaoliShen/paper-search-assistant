<script setup lang="ts">
import {computed, nextTick, onBeforeUnmount, onMounted, ref} from 'vue'
import {ElMessage} from 'element-plus'
import {
  Expand,
  Fold,
  Reading,
  Search,
} from '@element-plus/icons-vue'
import MarkdownIt from 'markdown-it'
import texmath from 'markdown-it-texmath'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import {
  GetPapers,
  type ChatMessage,
  type Paper,
  type PaperRanking,
  type PaperSearchPassage,
  type RerankStatus,
} from '@/request/api'
import {useUserstore} from '@/store/user'

type ChatTurn = ChatMessage & { id: number; isStreaming?: boolean }
const PASSAGE_TOP_K = 6
const RECOMMENDATION_TOP_K_MIN = 1
const RECOMMENDATION_TOP_K_MAX = 30

const userStore = useUserstore()
const question = ref('')
const papers = ref<Paper[]>([])
const resultPapers = ref<Paper[]>([])
const passages = ref<PaperSearchPassage[]>([])
const paperRankings = ref<PaperRanking[]>([])
const messages = ref<ChatTurn[]>([])
const searching = ref(false)
const provider = ref('')
const usedModel = ref('')
const rerankStatus = ref<RerankStatus>({
  enabled: false,
  model: '',
  provider: '',
  reason: '',
  candidate_count: 0,
})
const searched = ref(false)
const nextMessageId = ref(1)
const chatBodyRef = ref<HTMLElement | null>(null)
const readerPageRef = ref<HTMLElement | null>(null)
const evidenceCollapsed = ref(false)
const expandedAbstractIds = ref<Set<number>>(new Set())
const autoScrollEnabled = ref(true)
const freshSearchEnabled = ref(true)
const recommendationTopK = ref(18)
const evidenceWidth = ref(380)
const resizingEvidence = ref(false)
let typingQueue = ''
let typingTimer: number | undefined
let typingTargetId: number | null = null
let typingResolvers: Array<() => void> = []

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
}).use(texmath, {
  engine: katex,
  delimiters: 'dollars',
  katexOptions: {throwOnError: false},
})

const answerStatus = computed(() => {
  if (searching.value) return '生成中'
  if (searched.value) return '已完成'
  return '待提问'
})

const modelLabel = computed(() => {
  if (!usedModel.value) return '未调用模型'
  return `${provider.value || 'model'} / ${usedModel.value}`
})

const recommendedPapers = computed(() => paperRankings.value.map((ranking) => ({
  ranking,
  paper: findPaper(ranking.paper_id),
})))

const readerGridStyle = computed(() => ({
  '--evidence-width': evidenceCollapsed.value ? '0px' : `${evidenceWidth.value}px`,
}))

const fallbackRecommendationCount = computed(() => {
  if (paperRankings.value.length) return paperRankings.value.length
  return resultPapers.value.length
})

const evidenceSummary = computed(() => {
  if (!searched.value) return `全库 ${papers.value.length} 篇论文`
  return `推荐 ${fallbackRecommendationCount.value} 篇 · 命中 ${passages.value.length} 条`
})

function renderMarkdown(content: string) {
  return md.render(content || '')
}

function findPaper(paperId: number) {
  return papers.value.find((paper) => paper.id === paperId)
      || resultPapers.value.find((paper) => paper.id === paperId)
      || null
}

function sourceLabel(paper: Paper) {
  if (paper.arxiv_id || paper.source_url.includes('arxiv.org')) return '打开 arXiv'
  return '打开网址'
}

function localFileLabel(paper: Paper) {
  const type = paper.document_type?.toUpperCase() || '原文'
  return `打开 ${type}`
}

function abstractExpanded(paperId: number) {
  return expandedAbstractIds.value.has(paperId)
}

function toggleAbstract(paperId: number) {
  const next = new Set(expandedAbstractIds.value)
  if (next.has(paperId)) {
    next.delete(paperId)
  } else {
    next.add(paperId)
  }
  expandedAbstractIds.value = next
}

async function scrollChatToBottom() {
  await nextTick()
  if (chatBodyRef.value && autoScrollEnabled.value) {
    chatBodyRef.value.scrollTop = chatBodyRef.value.scrollHeight
  }
}

async function forceScrollChatToBottom() {
  autoScrollEnabled.value = true
  await nextTick()
  if (chatBodyRef.value) {
    chatBodyRef.value.scrollTop = chatBodyRef.value.scrollHeight
  }
}

function handleChatScroll() {
  const el = chatBodyRef.value
  if (!el) return
  const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
  autoScrollEnabled.value = distanceToBottom < 48
}

function resolveTypingDone() {
  const resolvers = typingResolvers
  typingResolvers = []
  resolvers.forEach((resolve) => resolve())
}

function appendMessageContent(messageId: number, content: string) {
  const message = messages.value.find((item) => item.id === messageId)
  if (message) {
    message.content += content
  }
}

function setMessageStreaming(messageId: number, isStreaming: boolean) {
  const message = messages.value.find((item) => item.id === messageId)
  if (message) {
    message.isStreaming = isStreaming
  }
}

function pumpTyping() {
  if (typingTargetId === null || !typingQueue) {
    typingTimer = undefined
    resolveTypingDone()
    return
  }

  const chars = Array.from(typingQueue)
  const nextText = chars[0] || ''
  typingQueue = chars.slice(1).join('')
  appendMessageContent(typingTargetId, nextText)
  void scrollChatToBottom()

  if (typingQueue) {
    typingTimer = window.setTimeout(() => {
      window.requestAnimationFrame(pumpTyping)
    }, 28)
  } else {
    typingTimer = undefined
    resolveTypingDone()
  }
}

function enqueueTyping(targetId: number, content: string) {
  if (!content) return
  typingTargetId = targetId
  typingQueue += content
  if (typingTimer === undefined) {
    pumpTyping()
  }
}

function flushTyping() {
  if (typingTimer !== undefined) {
    window.clearTimeout(typingTimer)
  }
  typingTimer = undefined
  if (typingTargetId !== null && typingQueue) {
    appendMessageContent(typingTargetId, typingQueue)
  }
  typingQueue = ''
  typingTargetId = null
  resolveTypingDone()
  void scrollChatToBottom()
}

function waitForTypingDone() {
  if (typingTimer === undefined && !typingQueue) {
    return Promise.resolve()
  }
  return new Promise<void>((resolve) => {
    typingResolvers.push(resolve)
  })
}

function clearTyping() {
  if (typingTimer !== undefined) {
    window.clearTimeout(typingTimer)
  }
  typingTimer = undefined
  typingQueue = ''
  typingTargetId = null
  resolveTypingDone()
}

async function loadPapers() {
  const response = await GetPapers({limit: 5000})
  papers.value = response.papers
}

function applyPassages(
    nextPassages: PaperSearchPassage[],
    nextPaperRankings: PaperRanking[] = [],
    nextRerankStatus?: RerankStatus,
) {
  passages.value = nextPassages
  paperRankings.value = nextPaperRankings
  if (nextRerankStatus) {
    rerankStatus.value = nextRerankStatus
  }
  const ids = new Set(nextPassages.map((item) => item.paper_id))
  resultPapers.value = papers.value.filter((paper) => ids.has(paper.id))
}

function parseSseEvent(raw: string) {
  let event = 'message'
  const dataLines: string[] = []
  for (const line of raw.split(/\r?\n/)) {
    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart())
    }
  }
  return {event, data: dataLines.join('\n')}
}

async function submitSearch() {
  if (searching.value) return
  const text = question.value.trim()
  if (!text) {
    ElMessage.warning('请输入要检索的问题')
    return
  }
  const scopedPaperIds = freshSearchEnabled.value
      ? []
      : paperRankings.value.map((item) => item.paper_id)
  if (!freshSearchEnabled.value && !scopedPaperIds.length) {
    ElMessage.warning('当前还没有可复用的推荐论文，请先开启重新检索完成一次搜索')
    return
  }
  recommendationTopK.value = clamp(
      Number(recommendationTopK.value) || 18,
      RECOMMENDATION_TOP_K_MIN,
      RECOMMENDATION_TOP_K_MAX,
  )

  const history = messages.value.map((message) => ({
    role: message.role,
    content: message.content,
  }))
  const assistantMessage: ChatTurn = {
    id: nextMessageId.value++,
    role: 'assistant',
    content: '',
    isStreaming: true,
  }

  messages.value.push({
    id: nextMessageId.value++,
    role: 'user',
    content: text,
  })
  messages.value.push(assistantMessage)

  searching.value = true
  searched.value = true
  evidenceCollapsed.value = false
  question.value = ''
  if (freshSearchEnabled.value) {
    passages.value = []
    paperRankings.value = []
    resultPapers.value = []
    expandedAbstractIds.value = new Set()
  }
  provider.value = ''
  usedModel.value = ''
  rerankStatus.value = {
    enabled: false,
    model: '',
    provider: '',
    reason: '',
    candidate_count: 0,
  }
  await forceScrollChatToBottom()

  try {
    const response = await fetch('/api/paper-search/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(userStore.token ? {Authorization: `Bearer ${userStore.token}`} : {}),
      },
      body: JSON.stringify({
        question: text,
        top_k: PASSAGE_TOP_K,
        recommendation_top_k: recommendationTopK.value,
        messages: history.slice(-8),
        candidate_paper_ids: scopedPaperIds,
        use_full_papers: !freshSearchEnabled.value,
      }),
    })
    if (!response.ok || !response.body) {
      throw new Error(`HTTP ${response.status}`)
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''
    const handleStreamEvent = (rawEvent: string) => {
      const {event, data} = parseSseEvent(rawEvent.trim())
      if (!data) return
      const payload = JSON.parse(data)
      if (event === 'sources') {
        if (freshSearchEnabled.value) {
          applyPassages(payload.passages || [], payload.paper_rankings || [], payload.rerank_status)
        } else if (payload.rerank_status) {
          rerankStatus.value = payload.rerank_status
          passages.value = []
        }
      } else if (event === 'delta') {
        enqueueTyping(assistantMessage.id, payload.content || '')
      } else if (event === 'done') {
        provider.value = payload.provider || ''
        usedModel.value = payload.used_model || ''
        flushTyping()
      }
    }
    while (true) {
      const {done, value} = await reader.read()
      if (done) {
        buffer += decoder.decode()
        break
      }
      buffer += decoder.decode(value, {stream: true})
      const events = buffer.split(/\r?\n\r?\n/)
      buffer = events.pop() || ''
      for (const rawEvent of events) {
        handleStreamEvent(rawEvent)
      }
    }
    if (buffer.trim()) {
      handleStreamEvent(buffer)
    }
    flushTyping()
    setMessageStreaming(assistantMessage.id, false)
  } catch (error) {
    clearTyping()
    const message = messages.value.find((item) => item.id === assistantMessage.id)
    if (message) {
      message.content = '检索失败，请确认业务层和算法层已启动。'
      message.isStreaming = false
    }
    ElMessage.error('检索失败，请确认业务层和算法层已启动')
  } finally {
    searching.value = false
    await scrollChatToBottom()
  }
}

async function openOriginalFileById(paperId: number) {
  try {
    const response = await fetch(`/api/papers/${paperId}/file`, {
      headers: userStore.token ? {Authorization: `Bearer ${userStore.token}`} : {},
    })
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    window.open(url, '_blank')
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (error) {
    ElMessage.error('原文打开失败')
  }
}

function openSourceUrl(url: string) {
  window.open(url, '_blank')
}

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function stopEvidenceResize() {
  resizingEvidence.value = false
  document.body.classList.remove('is-resizing-split')
  window.removeEventListener('pointermove', handleEvidenceResize)
  window.removeEventListener('pointerup', stopEvidenceResize)
}

function handleEvidenceResize(event: PointerEvent) {
  const page = readerPageRef.value
  if (!page) return
  const rect = page.getBoundingClientRect()
  const next = rect.right - event.clientX
  evidenceWidth.value = clamp(next, 300, Math.min(620, rect.width * 0.56))
}

function startEvidenceResize(event: PointerEvent) {
  if (evidenceCollapsed.value || window.matchMedia('(max-width: 1180px)').matches) return
  event.preventDefault()
  resizingEvidence.value = true
  document.body.classList.add('is-resizing-split')
  window.addEventListener('pointermove', handleEvidenceResize)
  window.addEventListener('pointerup', stopEvidenceResize)
}

onMounted(loadPapers)
onBeforeUnmount(stopEvidenceResize)
</script>

<template>
  <section
      ref="readerPageRef"
      :class="['reader-page', { 'evidence-hidden': evidenceCollapsed, resizing: resizingEvidence }]"
      :style="readerGridStyle"
  >
    <main class="reader-center">
      <header class="reader-hero">
        <div class="hero-badge">
          <el-icon><Reading /></el-icon>
          Paper Search Assistant
        </div>
        <h1>论文搜索助手</h1>
        <p>像对话一样检索论文库。系统会先检索原文证据，再流式生成带引用的回答。</p>
      </header>

      <section class="chat-card">
        <div class="chat-toolbar">
          <div>
            <strong>对话</strong>
            <span>{{ modelLabel }}</span>
          </div>
          <div class="chat-stats">
            <span>{{ answerStatus }}</span>
            <span>{{ passages.length }} 片段</span>
          </div>
        </div>

        <div ref="chatBodyRef" class="chat-body" @scroll="handleChatScroll">
          <div v-if="!messages.length" class="empty-chat">
            <div class="empty-icon">
              <el-icon><Reading /></el-icon>
            </div>
            <strong>向论文库提问</strong>
            <span>先在论文库页面上传 PDF/DOCX 或导入 arXiv 链接，然后输入问题开始检索。</span>
          </div>
          <article
              v-for="message in messages"
              :key="message.id"
              :class="[
                'chat-message',
                message.role,
                { typing: searching && message.role === 'assistant' && message.id === messages[messages.length - 1]?.id }
              ]"
          >
            <div class="message-role">{{ message.role === 'user' ? '我' : '助手' }}</div>
            <div
                v-if="message.isStreaming"
                class="message-content streaming-text"
            >{{ message.content || ' ' }}</div>
            <div
                v-else
                class="message-content"
                v-html="renderMarkdown(message.content || (searching ? ' ' : ''))"
            ></div>
          </article>
        </div>
      </section>

      <form class="ask-shell" @submit.prevent="submitSearch">
        <el-input
            v-model="question"
            :autosize="{ minRows: 2, maxRows: 6 }"
            placeholder="输入论文问题，例如：这些论文如何设计向量检索和重排序？"
            type="textarea"
            @keydown.ctrl.enter="submitSearch"
        />
        <el-button :loading="searching" native-type="submit" type="primary">
          <el-icon><Search /></el-icon>
          <span>发送</span>
        </el-button>
      </form>
    </main>

    <button
        v-if="evidenceCollapsed"
        class="restore-evidence"
        type="button"
        @click="evidenceCollapsed = false"
    >
      <el-icon><Expand /></el-icon>
      搜索栏
    </button>

    <div
        v-if="!evidenceCollapsed"
        class="reader-resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label="调整对话区和推荐栏宽度"
        @pointerdown="startEvidenceResize"
    ></div>

    <aside class="evidence-panel">
      <div class="evidence-head">
        <div class="evidence-title">
          <strong>搜索推荐栏</strong>
          <span>{{ evidenceSummary }}</span>
        </div>
        <button type="button" title="隐藏右侧栏" @click="evidenceCollapsed = true">
          <el-icon><Fold /></el-icon>
        </button>
      </div>

      <section class="recommendation-count-card">
        <div>
          <strong>推荐数量</strong>
          <span>控制右侧推荐栏论文数，上限 {{ RECOMMENDATION_TOP_K_MAX }} 篇</span>
        </div>
        <el-input-number
            v-model="recommendationTopK"
            :min="RECOMMENDATION_TOP_K_MIN"
            :max="RECOMMENDATION_TOP_K_MAX"
            :step="1"
            :controls="false"
            size="small"
        />
      </section>

      <section class="search-control-card">
        <div>
          <strong>重新检索</strong>
          <span>{{ freshSearchEnabled ? '开启：每次提问都重新检索全库' : '关闭：只在当前推荐论文范围内继续问答' }}</span>
        </div>
        <el-switch v-model="freshSearchEnabled" />
      </section>

      <section v-if="fallbackRecommendationCount" class="ranking-card">
        <div class="panel-section-title">
          <span>论文推荐</span>
          <small>{{ fallbackRecommendationCount }} 篇</small>
        </div>
        <article
            v-for="{ ranking, paper } in recommendedPapers"
            :key="ranking.paper_id"
            class="ranking-item"
        >
          <div class="ranking-main">
            <span>{{ paper?.title || ranking.paper_title }}</span>
            <small>论文分 {{ ranking.score.toFixed(3) }} · {{ ranking.passage_count }} 个证据片段</small>
          </div>
          <div v-if="paper" class="recommend-abstract">
            <p :class="{ expanded: abstractExpanded(paper.id) }">{{ paper.abstract || '未抽取到摘要。' }}</p>
            <button v-if="paper.abstract && paper.abstract.length > 120" type="button" @click="toggleAbstract(paper.id)">
              {{ abstractExpanded(paper.id) ? '收起摘要' : '展开完整摘要' }}
            </button>
          </div>
          <div v-if="paper" class="source-actions">
            <button type="button" @click="openOriginalFileById(paper.id)">{{ localFileLabel(paper) }}</button>
            <button v-if="paper.source_url" type="button" @click="openSourceUrl(paper.source_url)">
              {{ sourceLabel(paper) }}
            </button>
          </div>
        </article>
      </section>
    </aside>
  </section>
</template>

<style scoped>
.reader-page {
  --ink: #172128;
  --muted: #69747b;
  --line: #dce2e6;
  --soft: #f8faf9;
  --accent: #b9dd2f;
  --accent-dark: #516317;
  display: grid;
  grid-template-columns: minmax(420px, 1fr) 10px var(--evidence-width, 380px);
  min-height: calc(100vh - 70px);
  background: #f4f6f7;
  color: var(--ink);
}

.reader-page.evidence-hidden {
  grid-template-columns: minmax(0, 1fr);
}

:global(body.is-resizing-split) {
  cursor: col-resize;
  user-select: none;
}

.reader-center {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-width: 0;
  height: calc(100vh - 70px);
  padding: 22px 28px;
}

.reader-hero {
  width: min(900px, 100%);
  margin: 0 auto 14px;
}

.hero-badge {
  display: inline-flex;
  gap: 7px;
  align-items: center;
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid #d9e0e5;
  border-radius: 999px;
  background: #fff;
  color: var(--accent-dark);
  font-size: 12px;
  font-weight: 800;
}

h1,
p {
  margin: 0;
}

.reader-hero h1 {
  margin-top: 10px;
  font-size: 30px;
  line-height: 1.18;
  letter-spacing: 0;
}

.reader-hero p {
  max-width: 720px;
  margin-top: 7px;
  color: var(--muted);
  line-height: 1.55;
}

.chat-card {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  width: min(900px, 100%);
  min-height: 0;
  margin: 0 auto;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 18px 42px rgb(25 33 40 / 8%);
  overflow: hidden;
}

.chat-toolbar {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  padding: 13px 16px;
  border-bottom: 1px solid #e8edf0;
  background: #fbfcfb;
}

.chat-toolbar strong,
.chat-toolbar span {
  display: block;
}

.chat-toolbar strong {
  color: var(--ink);
  font-size: 15px;
}

.chat-toolbar span,
.chat-stats span {
  color: #748087;
  font-size: 12px;
}

.chat-stats {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.chat-stats span {
  min-height: 24px;
  padding: 4px 8px;
  border: 1px solid #dce2e6;
  border-radius: 999px;
  background: #fff;
}

.chat-body {
  min-height: 0;
  padding: 18px;
  overflow: auto;
}

.chat-body::-webkit-scrollbar,
.evidence-panel::-webkit-scrollbar {
  width: 8px;
}

.chat-body::-webkit-scrollbar-thumb,
.evidence-panel::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: #c7d0d6;
}

.empty-chat {
  display: grid;
  height: 100%;
  min-height: 320px;
  place-items: center;
  align-content: center;
  gap: 8px;
  color: #7a858b;
  text-align: center;
}

.empty-icon {
  display: grid;
  width: 48px;
  height: 48px;
  place-items: center;
  border-radius: 16px;
  background: #f0f6dd;
  color: var(--accent-dark);
  font-size: 24px;
}

.empty-chat strong {
  color: var(--ink);
  font-size: 18px;
}

.empty-chat span {
  max-width: 430px;
  line-height: 1.55;
}

.chat-message {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr);
  gap: 12px;
  margin-bottom: 18px;
}

.chat-message.user {
  grid-template-columns: minmax(0, 1fr) 52px;
}

.chat-message.user .message-role {
  grid-column: 2;
}

.chat-message.user .message-content {
  grid-column: 1;
  justify-self: end;
  max-width: 82%;
  background: #eef5db;
  border-color: #d6e8a2;
}

.message-role {
  display: inline-grid;
  align-self: start;
  height: 30px;
  place-items: center;
  border-radius: 999px;
  background: #eef2f3;
  color: #5e6a72;
  font-size: 12px;
}

.message-content {
  min-width: 0;
  max-width: 100%;
  min-height: 28px;
  padding: 12px 14px;
  border: 1px solid #e1e7ea;
  border-radius: 14px;
  background: #fff;
  color: #253038;
  line-height: 1.75;
  overflow-x: auto;
}

.streaming-text {
  white-space: pre-wrap;
  word-break: break-word;
}

.chat-message.typing .message-content::after {
  content: "";
  display: inline-block;
  width: 7px;
  height: 1.15em;
  margin-left: 3px;
  border-radius: 999px;
  background: #415512;
  vertical-align: -0.18em;
  animation: typing-caret 0.8s steps(2, start) infinite;
}

@keyframes typing-caret {
  50% {
    opacity: 0;
  }
}

.ask-shell {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 104px;
  gap: 10px;
  width: min(900px, 100%);
  margin: 14px auto 0;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 14px 34px rgb(25 33 40 / 7%);
}

.ask-shell :deep(.el-textarea__inner) {
  min-height: 52px !important;
  border: 0;
  box-shadow: none;
  resize: none;
  font-size: 15px;
  line-height: 1.6;
}

.ask-shell :deep(.el-button) {
  height: 100%;
  min-height: 52px;
  border-radius: 14px;
  font-weight: 700;
}

.evidence-panel {
  display: grid;
  grid-auto-rows: max-content;
  gap: 12px;
  height: calc(100vh - 70px);
  padding: 14px;
  border-left: 1px solid #d9e0e5;
  background: #fbfcfb;
  overflow: auto;
}

.reader-page.evidence-hidden .evidence-panel {
  display: none;
}

.reader-resizer {
  position: relative;
  cursor: col-resize;
  touch-action: none;
  background: #f4f6f7;
}

.reader-resizer::before {
  content: "";
  position: absolute;
  inset: 14px 3px;
  border-radius: 999px;
  background: #cfd8dd;
  transition: background 0.15s ease, inset 0.15s ease;
}

.reader-resizer:hover::before,
.reader-page.resizing .reader-resizer::before {
  inset: 10px 2px;
  background: #98ad32;
}

.evidence-head,
.panel-section-title {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.evidence-title {
  min-width: 0;
}

.evidence-head strong,
.panel-section-title span {
  display: block;
  color: var(--ink);
  font-weight: 800;
}

.evidence-head span,
.panel-section-title small {
  display: block;
  margin-top: 3px;
  color: #77838a;
  font-size: 12px;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.evidence-head button,
.restore-evidence,
.ranking-main,
.source-actions button {
  border: 0;
  background: transparent;
  cursor: pointer;
  font: inherit;
}

.evidence-head button {
  display: grid;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  place-items: center;
  border: 1px solid #d9e0e5;
  border-radius: 10px;
  background: #fff;
  color: #33424b;
}

.restore-evidence {
  position: fixed;
  right: 18px;
  top: 86px;
  z-index: 20;
  display: inline-flex;
  gap: 6px;
  align-items: center;
  min-height: 36px;
  padding: 0 12px;
  border: 1px solid #d9e0e5;
  border-radius: 999px;
  background: #fff;
  color: #253038;
  box-shadow: 0 10px 24px rgb(25 33 40 / 13%);
}

.recommendation-count-card,
.search-control-card,
.ranking-card {
  padding: 13px;
  border: 1px solid #dce2e6;
  border-radius: 16px;
  background: #fff;
}

.recommendation-count-card,
.search-control-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
}

.recommendation-count-card strong,
.recommendation-count-card span,
.search-control-card strong,
.search-control-card span {
  display: block;
}

.recommendation-count-card strong,
.search-control-card strong {
  color: var(--ink);
  font-weight: 800;
}

.recommendation-count-card span,
.search-control-card span {
  margin-top: 3px;
  color: #6f777c;
  font-size: 12px;
  line-height: 1.35;
}

.recommendation-count-card :deep(.el-input-number) {
  width: 72px;
}

.recommendation-count-card :deep(.el-input__wrapper) {
  border-radius: 10px;
}

.ranking-card {
  display: grid;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
}

.ranking-item {
  box-sizing: border-box;
  display: block;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  padding: 10px;
  border: 1px solid #e1e7ea;
  border-radius: 12px;
  background: #fbfcfb;
  color: var(--ink);
  overflow: hidden;
  text-align: left;
}

.ranking-item:hover,
.source-actions button:hover {
  border-color: #c5d976;
}

.ranking-main {
  min-width: 0;
  padding: 0;
  color: inherit;
  text-align: left;
}

.ranking-main span,
.ranking-main small {
  display: block;
}

.ranking-main span {
  font-weight: 700;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.ranking-main small {
  margin-top: 5px;
  color: #7b858b;
}

.message-content :deep(p),
.recommend-abstract p {
  margin: 0 0 8px;
}

.message-content :deep(ul),
.message-content :deep(ol) {
  padding-left: 22px;
}

.message-content :deep(table) {
  width: 100%;
  margin: 10px 0;
  border-collapse: collapse;
  font-size: 14px;
}

.message-content :deep(th),
.message-content :deep(td) {
  padding: 8px;
  border: 1px solid #ccd5d9;
  text-align: left;
}

.message-content :deep(th) {
  background: #f0f4f5;
  color: #263238;
}

.message-content :deep(.katex-display) {
  overflow-x: auto;
  overflow-y: hidden;
}

.recommend-abstract {
  margin-top: 9px;
}

.recommend-abstract p {
  color: #667178;
  line-height: 1.55;
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
}

.recommend-abstract p.expanded {
  display: block;
}

.recommend-abstract button {
  margin-top: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #415512;
  cursor: pointer;
  font: inherit;
  font-size: 12px;
  font-weight: 800;
}

.source-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.source-actions button {
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid #d8e3b3;
  border-radius: 999px;
  background: #f3f8e6;
  color: #415512;
  font-size: 12px;
  font-weight: 800;
}

@media (max-width: 1180px) {
  .reader-page,
  .reader-page.evidence-hidden {
    grid-template-columns: 1fr;
  }

  .reader-resizer {
    display: none;
  }

  .reader-center {
    height: auto;
    min-height: calc(100vh - 70px);
  }

  .evidence-panel {
    height: auto;
    border-left: 0;
    border-top: 1px solid #d9e0e5;
  }

  .reader-page.evidence-hidden .evidence-panel {
    display: none;
  }
}

@media (max-width: 640px) {
  .reader-center {
    padding: 16px 12px;
  }

  .reader-hero h1 {
    font-size: 24px;
  }

  .chat-message,
  .chat-message.user {
    grid-template-columns: 1fr;
  }

  .chat-message.user .message-role,
  .chat-message.user .message-content {
    grid-column: 1;
  }

  .chat-message.user .message-content {
    max-width: 100%;
  }

  .message-role {
    justify-self: start;
    padding: 0 10px;
  }

  .ask-shell {
    grid-template-columns: 1fr;
  }

  .ask-shell :deep(.el-button) {
    min-height: 42px;
  }
}
</style>

<template>
  <div class="app">
    <!-- Sidebar -->
    <aside class="sidebar" :class="{ open: sidebarOpen }">
      <div class="sidebar-inner">
        <div class="sidebar-header">
          <div class="sidebar-header-top">
            <svg class="sidebar-logo" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>
            </svg>
            <span class="sidebar-heading">对话列表</span>
          </div>
          <button class="sidebar-toggle" @click="sidebarOpen = false" title="收起侧边栏">
            <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M10 4L6 8l4 4"/></svg>
          </button>
        </div>

        <div class="conv-list">
          <div
            v-for="conv in conversations"
            :key="conv.id"
            class="conv-item"
            :class="{ active: conv.id === currentConvId }"
            @click="switchConversation(conv.id)"
          >
            <div class="conv-icon">
              <svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor"><path d="M8 1a4 4 0 100 8 4 4 0 000-8zM2 15c0-3.3 2.7-6 6-6s6 2.7 6 6H2z"/></svg>
            </div>
            <span class="conv-title">{{ conv.title }}</span>
            <div class="conv-meta">
              <span class="conv-count">{{ messagesMap[conv.id]?.length || conv.msg_count || 0 }}</span>
              <button class="conv-del" @click.stop="deleteConversation(conv.id)" title="删除对话">
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>
              </button>
            </div>
          </div>
          <div v-if="conversations.length === 0" class="conv-empty">暂无对话</div>
        </div>

        <div class="sidebar-footer">
          <button class="new-chat-btn" @click="newConversation">
            <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M8 2v12M2 8h12"/></svg>
            新对话
          </button>
        </div>
      </div>
    </aside>

    <!-- Sidebar overlay (mobile) -->
    <div v-if="sidebarOpen" class="sidebar-overlay" @click="sidebarOpen = false"></div>

    <!-- Main -->
    <div class="main">
      <!-- Top bar -->
      <header class="topbar">
        <div class="topbar-left">
          <button v-if="!sidebarOpen" class="topbar-menu" @click="sidebarOpen = true" title="展开侧边栏">
            <svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M3 5h14M3 10h14M3 15h14"/></svg>
          </button>
          <h1 class="topbar-title">RAG 知识库</h1>
          <span class="topbar-models">{{ status.embedding_model || '-' }}<template v-if="status.rerank_model"> · {{ status.rerank_model }}</template></span>
        </div>
        <div class="topbar-right">
          <button class="topbar-btn" @click="openUpload">上传文档</button>
          <button class="topbar-btn" @click="openKb">
            知识库
            <span v-if="status.doc_count" class="kb-badge">{{ status.doc_count }}</span>
          </button>
          <button class="topbar-icon-btn" @click="toggleSearch" title="搜索消息">
            <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="9" cy="9" r="4"/><path d="M12 12l3 3"/></svg>
          </button>
          <label class="rerank-toggle" title="Rerank 重排序">
            <input type="checkbox" v-model="useRerank" :disabled="!status.rerank_model" />
            <span class="rerank-track"><span class="rerank-thumb"></span></span>
            <span class="rerank-label">Rerank</span>
          </label>
        </div>
      </header>

      <!-- Active docs bar -->
      <div v-if="activeDocNames.length > 0" class="docs-bar">
        <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M2 2h12v12H2zM6 2v12M10 2v12"/></svg>
        <span class="docs-bar-label">筛选文档：</span>
        <span v-for="name in activeDocNames" :key="name" class="docs-tag">{{ name }}</span>
        <button class="docs-clear" @click="clearDocSelection">清除</button>
      </div>

      <!-- Search bar -->
      <div v-if="searchOpen" class="search-bar">
        <svg class="search-bar-icon" viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="9" cy="9" r="4"/><path d="M12 12l3 3"/></svg>
        <input
          v-model="searchQuery"
          type="text"
          class="search-bar-input"
          placeholder="搜索消息..."
          ref="searchInput"
        />
        <span v-if="searchQuery" class="search-bar-count">找到 {{ displayMessages.length }} 条</span>
        <button v-if="searchQuery" class="search-bar-clear" @click="clearSearch">
          <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>
        </button>
      </div>

      <!-- Chat area -->
      <div class="chat" ref="chatContainer">
        <div v-if="displayMessages.length === 0 && !searchQuery" class="chat-empty">
          <div class="chat-empty-icon">
            <svg viewBox="0 0 40 40" width="40" height="40" fill="none" stroke="#D1D1D6" stroke-width="1.5">
              <rect x="4" y="6" width="32" height="22" rx="3"/>
              <path d="M12 14h16M12 19h12M12 24h8"/>
              <path d="M28 28v6l-6-4h-6"/>
            </svg>
          </div>
          <p class="chat-empty-text">上传文档后开始提问</p>
        </div>
        <div v-else-if="displayMessages.length === 0 && searchQuery" class="chat-empty">
          <p class="chat-empty-text">未找到匹配 "{{ searchQuery }}" 的消息</p>
        </div>

        <div v-for="(msg, i) in displayMessages" :key="i" class="msg" :class="msg.role">
          <div class="msg-header">
            <span class="msg-author">{{ msg.role === 'user' ? '你' : '助手' }}</span>
            <button class="msg-del" @click="deleteMessage(i)" title="删除此消息及之后内容">
              <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>
            </button>
          </div>
          <div class="msg-bubble">{{ msg.content }}</div>
          <div v-if="msg.role === 'assistant' && msg.retrieved && msg.retrieved.length" class="retrieved">
            <button class="retrieved-toggle" @click="msg.showRetrieved = !msg.showRetrieved">
              <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M2 4h12M2 8h12M2 12h8"/></svg>
              检索结果（{{ msg.retrieved.length }}）
              <svg class="retrieved-arrow" :class="{ open: msg.showRetrieved }" viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 4l4 4-4 4"/></svg>
            </button>
            <div v-if="msg.showRetrieved" class="retrieved-list">
              <div v-for="(chunk, j) in msg.retrieved" :key="j" class="retrieved-item">
                <div class="retrieved-head">
                  <span class="retrieved-source">{{ chunk.filename }}</span>
                  <div class="retrieved-scores">
                    <span class="score-tag">V {{ formatSimilarity(chunk.score) }}</span>
                    <span v-if="chunk.rerank_score !== undefined" class="score-tag is-rerank">R {{ (chunk.rerank_score * 100).toFixed(1) }}</span>
                  </div>
                </div>
                <div class="retrieved-bar"><div class="retrieved-fill" :style="{ width: similarityPct(chunk.score) + '%' }"></div></div>
                <div class="retrieved-text">{{ chunk.content }}</div>
              </div>
            </div>
          </div>
        </div>

        <div v-if="loading" class="msg assistant">
          <div class="msg-header"><span class="msg-author">助手</span></div>
          <div class="msg-bubble thinking">
            <span class="dot dot-1">.</span><span class="dot dot-2">.</span><span class="dot dot-3">.</span>
          </div>
        </div>
      </div>

      <!-- Input area -->
      <div class="input-area">
        <div class="input-box">
          <input
            v-model="question"
            type="text"
            class="input-field"
            placeholder="输入问题..."
            @keydown.enter="sendQuestion"
            :disabled="loading || !currentConvId"
          />
          <button class="send-btn" @click="sendQuestion" :disabled="loading || !question.trim() || !currentConvId" title="发送">
            <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M9 11L5 3l14 7-14 7 4-8z"/>
            </svg>
          </button>
        </div>
      </div>
    </div>

    <!-- Upload Modal -->
    <div v-if="showUploadModal" class="modal-mask" @click.self="closeUpload">
      <div class="modal">
        <div class="modal-head">
          <h3 class="modal-title">上传文档</h3>
          <button class="modal-close" @click="closeUpload">
            <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="upload-tabs">
            <button :class="{ active: uploadMode === 'file' }" @click="uploadMode = 'file'">文件</button>
            <button :class="{ active: uploadMode === 'text' }" @click="uploadMode = 'text'">文本</button>
          </div>

          <div v-if="uploadMode === 'file'" class="upload-file-row">
            <input type="file" id="file-input" accept=".txt,.md,.pdf,.docx" @change="handleFileSelect" />
            <label for="file-input" class="file-btn">
              <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M8 2v12M2 8h12"/></svg>
              选择文件
            </label>
            <span class="file-name">{{ selectedFile?.name || '未选择文件' }}</span>
          </div>
          <div v-else>
            <textarea v-model="textInput" placeholder="粘贴或输入文本内容..." rows="6" class="upload-textarea"></textarea>
          </div>

          <div class="upload-opts">
            <div class="opt-group">
              <div class="opt-group-head">
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M2 4h12M2 8h12M2 12h6"/></svg>
                一级切片
              </div>
              <div class="opt-row">
                <div class="opt"><label>策略</label>
                  <select v-model="chunkStrategy">
                    <option value="fixed">固定长度</option>
                    <option value="recursive">递归</option>
                    <option value="parent">父级结构</option>
                  </select>
                </div>
                <div class="opt"><label>大小</label><input type="number" v-model.number="chunkSize" min="100" max="2000" step="100" /></div>
                <div class="opt"><label>重叠</label><input type="number" v-model.number="overlap" min="0" max="500" step="50" /></div>
              </div>
            </div>

            <div class="opt-group">
              <div class="opt-group-head opt-toggle" @click="enableSecondChunk = !enableSecondChunk">
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2" y="2" width="12" height="12" rx="2"/><path d="M6 8l2 2 4-4"/></svg>
                二级切片
                <label class="toggle-mini">
                  <input type="checkbox" v-model="enableSecondChunk" />
                  <span class="toggle-mini-track"><span class="toggle-mini-thumb"></span></span>
                </label>
              </div>
              <div v-if="enableSecondChunk" class="opt-row">
                <div class="opt"><label>策略</label>
                  <select v-model="secondChunkStrategy">
                    <option value="fixed">固定长度</option>
                    <option value="recursive">递归</option>
                    <option value="parent">父级结构</option>
                  </select>
                </div>
                <div class="opt"><label>大小</label><input type="number" v-model.number="secondChunkSize" min="50" max="1000" step="50" /></div>
                <div class="opt"><label>重叠</label><input type="number" v-model.number="secondOverlap" min="0" max="200" step="20" /></div>
              </div>
              <div v-if="enableSecondChunk" class="opt-hint">先按一级参数粗分，再对每段按二级参数细分</div>
            </div>
          </div>

          <button class="btn-primary" style="width:100%" @click="uploadFile" :disabled="uploading || (!selectedFile && uploadMode === 'file') || (!textInput && uploadMode === 'text')">
            {{ uploading ? '解析中...' : '解析并预览切片' }}
          </button>
          <div v-if="uploadResult?.error" class="msg-error" style="margin-top:10px">{{ uploadResult.error }}</div>

          <div v-if="previewChunks.length > 0" class="chunks-section">
            <div class="chunks-head">
              <span>切片（{{ previewChunks.filter(c => c.selected).length }}/{{ previewChunks.length }} 已选）</span>
              <div class="chunks-actions">
                <button class="btn-text" @click="selectAll">{{ allSelected ? '取消全选' : '全选' }}</button>
                <button class="btn-primary small" @click="saveChunks" :disabled="saving">{{ saving ? '保存中...' : `保存 (${selectedCount})` }}</button>
              </div>
            </div>
            <div class="chunks-list">
              <div v-for="chunk in previewChunks" :key="chunk.index" class="chunk-item" :class="{ selected: chunk.selected }">
                <label class="chunk-check"><input type="checkbox" v-model="chunk.selected" /><span class="chunk-num">#{{ chunk.index + 1 }}</span></label>
                <div class="chunk-text">{{ chunk.content }}</div>
              </div>
            </div>
          </div>
          <div v-if="saveSuccess" class="msg-success" style="margin-top:10px"><svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 8l4 4 8-8"/></svg> 保存成功（{{ saveSuccess }} 个切片）</div>
        </div>
      </div>
    </div>

    <!-- KB Modal -->
    <div v-if="showKbModal" class="modal-mask" @click.self="closeKb">
      <div class="modal modal-kb">
        <div class="modal-head">
          <h3 class="modal-title">知识库</h3>
          <button class="modal-close" @click="closeKb">
            <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="kb-grid">
            <div class="kb-stat"><span class="kb-stat-label">文档数</span><span class="kb-stat-value">{{ status.doc_count || 0 }}</span></div>
            <div v-if="status.docs" class="kb-stat"><span class="kb-stat-label">切片数</span><span class="kb-stat-value">{{ status.docs.reduce((s, d) => s + d.count, 0) || 0 }}</span></div>
            <div class="kb-stat kb-stat-wide"><span class="kb-stat-label">向量模型</span><span class="kb-stat-value mono">{{ status.embedding_model || '-' }}</span></div>
            <div v-if="status.rerank_model" class="kb-stat kb-stat-wide"><span class="kb-stat-label">Rerank</span><span class="kb-stat-value mono">{{ status.rerank_model }}</span></div>
          </div>

          <div v-if="status.docs && status.docs.length > 0" class="kb-docs">
            <div class="kb-docs-head">文档列表 <span class="kb-docs-hint">勾选 = 当前对话使用</span></div>
            <div v-for="doc in status.docs" :key="doc.filename" class="kb-doc">
              <div class="kb-doc-main">
                <label class="kb-doc-check">
                  <input type="checkbox" :checked="isDocSelected(doc.filename)" @change="toggleDocSelection(doc.filename)" />
                </label>
                <div class="kb-doc-info">
                  <div class="kb-doc-top">
                    <span class="kb-doc-name">{{ doc.filename }}</span>
                    <span class="kb-doc-count">{{ doc.count }} 切片</span>
                    <span class="type-tag">{{ doc.filename?.split('.').pop() || '?' }}</span>
                  </div>
                  <div class="kb-doc-desc">
                    <template v-if="editingDesc === doc.filename">
                      <input class="desc-input" v-model="descEditText" @keydown.enter="saveDesc(doc.filename)" @blur="saveDesc(doc.filename)" ref="descInput" />
                    </template>
                    <template v-else>
                      <span class="kb-desc-text" @click="startEditDesc(doc.filename)">{{ docMeta[doc.filename] || '添加描述...' }}</span>
                      <button class="desc-edit" @click="startEditDesc(doc.filename)">
                        <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M11 2l3 3-8 8H3v-3z"/></svg>
                      </button>
                    </template>
                  </div>
                </div>
              </div>
              <button class="doc-del" @click="deleteDoc(doc.filename)" title="删除">
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M2 4h12M5 4V2h6v2M3 4v10a1 1 0 001 1h8a1 1 0 001-1V4"/></svg>
              </button>
            </div>
            <div v-if="selectedDocsCount > 0" class="kb-filter-note">已选 {{ selectedDocsCount }} 个文档 <button class="btn-text" style="margin-left:8px" @click="clearDocSelection">清除筛选（使用全部）</button></div>
            <div v-else class="kb-filter-note">当前使用全部文档</div>
          </div>
          <div v-else class="kb-empty">知识库为空</div>

          <div class="kb-foot">
            <button class="btn-text" @click="loadStatus; loadDocMeta()">刷新状态</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick } from 'vue'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:9000'

const selectedFile = ref(null)
const textInput = ref('')
const uploadMode = ref('file')
const chunkStrategy = ref('fixed')
const chunkSize = ref(500)
const overlap = ref(50)
const uploading = ref(false)
const saving = ref(false)
const saveSuccess = ref(null)
const enableSecondChunk = ref(false)
const secondChunkStrategy = ref('fixed')
const secondChunkSize = ref(200)
const secondOverlap = ref(20)
const uploadResult = ref(null)
const previewChunks = ref([])
const status = ref({})
const question = ref('')
const loading = ref(false)
const showUploadModal = ref(false)
const showKbModal = ref(false)
const chatContainer = ref(null)
const useRerank = ref(false)
const sidebarOpen = ref(true)
const searchQuery = ref('')
const searchOpen = ref(false)
const searchInput = ref(null)
const conversations = ref([])
const currentConvId = ref(null)
const messagesMap = ref({})
const docMeta = ref({})
const editingDesc = ref(null)
const descEditText = ref('')

const currentMessages = computed(() => messagesMap.value[currentConvId.value] || [])

const displayMessages = computed(() => {
  if (!searchQuery.value.trim()) return currentMessages.value
  const q = searchQuery.value.toLowerCase()
  return currentMessages.value.filter(m => m.content.toLowerCase().includes(q))
})
const allSelected = computed(() => previewChunks.value.length > 0 && previewChunks.value.every(c => c.selected))
const selectedCount = computed(() => previewChunks.value.filter(c => c.selected).length)

function similarityPct(score) { return Math.round((1 / (1 + score)) * 100) }
function formatSimilarity(score) { return ((1 / (1 + score)) * 100).toFixed(1) }

const activeDocNames = computed(() => {
  const conv = conversations.value.find(c => c.id === currentConvId.value)
  return conv?.config?.selected_docs || []
})
const selectedDocsCount = computed(() => activeDocNames.value.length)

function isDocSelected(filename) {
  return activeDocNames.value.includes(filename)
}

function toggleDocSelection(filename) {
  const conv = conversations.value.find(c => c.id === currentConvId.value)
  if (!conv) return
  if (!conv.config) conv.config = { selected_docs: [] }
  const docs = conv.config.selected_docs
  const idx = docs.indexOf(filename)
  if (idx >= 0) docs.splice(idx, 1)
  else docs.push(filename)
  saveConvConfig(conv.id, conv.config)
}

function clearDocSelection() {
  const conv = conversations.value.find(c => c.id === currentConvId.value)
  if (!conv) return
  conv.config = { selected_docs: [] }
  saveConvConfig(conv.id, conv.config)
}

async function saveConvConfig(id, config) {
  try {
    await fetch(`${API_BASE}/api/rag/conversations/config/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id, config }),
    })
  } catch (e) { console.error(e) }
}

async function loadDocMeta() {
  try {
    const res = await fetch(`${API_BASE}/api/rag/docs/meta/`)
    docMeta.value = await res.json()
  } catch (e) { console.error(e) }
}

function startEditDesc(filename) {
  editingDesc.value = filename
  descEditText.value = docMeta.value[filename] || ''
  nextTick(() => {
    const el = document.querySelector('.desc-input')
    if (el) el.focus()
  })
}

async function saveDesc(filename) {
  if (editingDesc.value !== filename) return
  editingDesc.value = null
  try {
    await fetch(`${API_BASE}/api/rag/docs/meta/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename, description: descEditText.value }),
    })
    docMeta.value = { ...docMeta.value, [filename]: descEditText.value }
  } catch (e) { console.error(e) }
}

function toggleSearch() {
  searchOpen.value = !searchOpen.value
  if (!searchOpen.value) { searchQuery.value = '' }
  else { nextTick(() => { if (searchInput.value) searchInput.value.focus() }) }
}
function clearSearch() { searchQuery.value = ''; if (searchInput.value) searchInput.value.focus() }

function openUpload() {
  showUploadModal.value = true; showKbModal.value = false
  selectedFile.value = null; textInput.value = ''
  previewChunks.value = []; uploadResult.value = null; saveSuccess.value = null
}
function closeUpload() { showUploadModal.value = false; previewChunks.value = []; uploadResult.value = null; saveSuccess.value = null }
function openKb() { showKbModal.value = true; showUploadModal.value = false; loadStatus(); loadDocMeta() }
function closeKb() { showKbModal.value = false }

function handleFileSelect(e) { selectedFile.value = e.target.files[0]; uploadResult.value = null; previewChunks.value = [] }

async function uploadFile() {
  uploading.value = true; uploadResult.value = null; previewChunks.value = []; saveSuccess.value = null
  let fileToUpload = selectedFile.value
  if (uploadMode.value === 'text' && textInput.value.trim()) {
    fileToUpload = new File([textInput.value], 'text_input.txt', { type: 'text/plain' })
  }
  if (!fileToUpload) { uploading.value = false; return }
  const fd = new FormData()
  fd.append('file', fileToUpload)
  fd.append('strategy', chunkStrategy.value)
  fd.append('chunk_size', chunkSize.value)
  fd.append('overlap', overlap.value)
  if (enableSecondChunk.value) {
    fd.append('second_strategy', secondChunkStrategy.value)
    fd.append('second_chunk_size', secondChunkSize.value)
    fd.append('second_overlap', secondOverlap.value)
  }
  try {
    const res = await fetch(`${API_BASE}/api/rag/upload/`, { method: 'POST', body: fd })
    const data = await res.json()
    uploadResult.value = data
    if (data.preview) previewChunks.value = data.chunks || []
  } catch (e) { uploadResult.value = { error: '上传失败: ' + e.message } }
  finally { uploading.value = false }
}

function selectAll() { const n = !allSelected.value; previewChunks.value.forEach(c => c.selected = n) }

async function saveChunks() {
  if (selectedCount.value === 0) { alert('请至少选择一个切片'); return }
  saving.value = true; saveSuccess.value = null
  try {
    const selectedContents = previewChunks.value.filter(c => c.selected).map(c => c.content)
    const res = await fetch(`${API_BASE}/api/rag/save/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename: uploadResult.value.filename, strategy: uploadResult.value.strategy, selected_chunks: selectedContents }),
    })
    const data = await res.json()
    if (data.success) { saveSuccess.value = data.chunks; previewChunks.value = []; loadStatus() }
    else alert(data.error || '保存失败')
  } catch (e) { alert('保存失败: ' + e.message) }
  finally { saving.value = false }
}

async function loadStatus() {
  try { const res = await fetch(`${API_BASE}/api/rag/status/`); status.value = await res.json() }
  catch (e) { console.error(e) }
}
async function deleteDoc(filename) {
  if (!confirm(`确定从知识库删除 "${filename}" ？`)) return
  try {
    const res = await fetch(`${API_BASE}/api/rag/delete/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename }),
    })
    const data = await res.json()
    if (data.success) loadStatus()
    else alert(data.error || '删除失败')
  } catch (e) { alert('删除失败: ' + e.message) }
}

async function loadConversations() {
  try {
    const res = await fetch(`${API_BASE}/api/rag/conversations/`)
    conversations.value = await res.json()
    if (conversations.value.length > 0 && !currentConvId.value) {
      currentConvId.value = conversations.value[0].id
      await loadMessages(currentConvId.value)
    }
  } catch (e) { console.error(e) }
}
async function loadMessages(convId) {
  try {
    const res = await fetch(`${API_BASE}/api/rag/conversations/${convId}/messages/`)
    const data = await res.json()
    messagesMap.value = { ...messagesMap.value, [convId]: data.messages || [] }
    scrollToBottom()
  } catch (e) { console.error(e) }
}
async function switchConversation(id) {
  if (id === currentConvId.value) return
  currentConvId.value = id
  if (!messagesMap.value[id]) await loadMessages(id)
  else scrollToBottom()
}
async function newConversation() {
  try {
    const res = await fetch(`${API_BASE}/api/rag/conversations/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: '新对话', config: { selected_docs: [] } }),
    })
    const conv = await res.json()
    conversations.value.push({ id: conv.id, title: conv.title, msg_count: 0, config: { selected_docs: [] } })
    messagesMap.value = { ...messagesMap.value, [conv.id]: [] }
    currentConvId.value = conv.id; scrollToBottom()
  } catch (e) { console.error(e) }
}
async function deleteConversation(id) {
  if (!confirm('确定删除此对话？')) return
  try {
    await fetch(`${API_BASE}/api/rag/conversations/delete/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    })
    conversations.value = conversations.value.filter(c => c.id !== id)
    const newMap = { ...messagesMap.value }; delete newMap[id]; messagesMap.value = newMap
    if (currentConvId.value === id) { currentConvId.value = conversations.value[0]?.id || null; if (currentConvId.value) loadMessages(currentConvId.value) }
  } catch (e) { console.error(e) }
}
async function deleteMessage(index) {
  if (!confirm('确定删除此消息及之后所有消息？')) return
  try {
    const res = await fetch(`${API_BASE}/api/rag/conversations/delete_message/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ conversation_id: currentConvId.value, index }),
    })
    const data = await res.json()
    if (data.success) {
      messagesMap.value = { ...messagesMap.value, [currentConvId.value]: data.messages || [] }
      const conv = conversations.value.find(c => c.id === currentConvId.value)
      if (conv) conv.msg_count = data.messages.length
    }
  } catch (e) { console.error(e) }
}

async function sendQuestion() {
  if (!question.value.trim() || loading.value || !currentConvId.value) return
  const q = question.value.trim()
  question.value = ''; loading.value = true

  const msgs = messagesMap.value[currentConvId.value] || []
  msgs.push({ role: 'user', content: q })
  messagesMap.value = { ...messagesMap.value, [currentConvId.value]: msgs }

  const conv = conversations.value.find(c => c.id === currentConvId.value)
  const selectedDocs = conv?.config?.selected_docs || []

  try {
    const res = await fetch(`${API_BASE}/api/rag/chat/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q, use_rerank: useRerank.value, conversation_id: currentConvId.value, selected_docs: selectedDocs }),
    })
    const data = await res.json()
    const currentMsgs = messagesMap.value[currentConvId.value] || []
    if (data.error) currentMsgs.push({ role: 'assistant', content: data.error })
    else {
      currentMsgs.push({ role: 'assistant', content: data.answer || '(空回答)', retrieved: data.retrieved_chunks || [], showRetrieved: false })
      if (conv && data.messages) {
        conv.msg_count = data.messages.length
        const first = data.messages.find(m => m.role === 'user')
        if (first && (conv.title === '新对话' || !conv.title)) conv.title = first.content.length > 20 ? first.content.slice(0, 20) + '…' : first.content
      }
    }
    messagesMap.value = { ...messagesMap.value, [currentConvId.value]: currentMsgs }
  } catch (e) {
    const errMsgs = messagesMap.value[currentConvId.value] || []
    errMsgs.push({ role: 'assistant', content: '请求失败: ' + e.message })
    messagesMap.value = { ...messagesMap.value, [currentConvId.value]: errMsgs }
  } finally { loading.value = false; scrollToBottom() }
}

function scrollToBottom() { nextTick(() => { if (chatContainer.value) chatContainer.value.scrollTop = chatContainer.value.scrollHeight }) }

onMounted(() => { loadStatus(); loadConversations(); loadDocMeta() })
</script>

<style scoped>
*,
*::before,
*::after {
  box-sizing: border-box;
}

/* Hide scrollbars globally */
.conv-list,
.chat,
.chunks-list,
.modal-body {
  scrollbar-width: none;
  -ms-overflow-style: none;
}
.conv-list::-webkit-scrollbar,
.chat::-webkit-scrollbar,
.chunks-list::-webkit-scrollbar,
.modal-body::-webkit-scrollbar {
  display: none;
}

/* ── App Container ── */
.app {
  height: 100vh;
  display: flex;
  background: linear-gradient(135deg, #F0F5FF 0%, #F5F8FC 25%, #EEF2FA 50%, #F0F6FF 75%, #F5F8FC 100%);
  background-size: 200% 200%;
  animation: bgFloat 20s ease infinite;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Noto Sans SC", "Segoe UI", Roboto, sans-serif;
  color: #1D1D1F;
  overflow: hidden;
}
@keyframes bgFloat {
  0% { background-position: 0% 50%; }
  25% { background-position: 100% 0%; }
  50% { background-position: 100% 100%; }
  75% { background-position: 0% 100%; }
  100% { background-position: 0% 50%; }
}

/* ── Sidebar ── */
.sidebar {
  width: 0;
  overflow: hidden;
  transition: width 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  flex-shrink: 0;
  z-index: 100;
}
.sidebar.open {
  width: 280px;
}

.sidebar-inner {
  width: 280px;
  height: 100%;
  background: rgba(255,255,255,0.78);
  -webkit-backdrop-filter: blur(20px);
  backdrop-filter: blur(20px);
  border-right: 1px solid rgba(0,0,0,0.06);
  display: flex;
  flex-direction: column;
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 16px 14px;
  border-bottom: 1px solid rgba(0,0,0,0.05);
  flex-shrink: 0;
}
.sidebar-header-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.sidebar-logo {
  color: #8E8E93;
  flex-shrink: 0;
}
.sidebar-heading {
  font-size: 13px;
  font-weight: 600;
  color: #8E8E93;
  letter-spacing: 0.3px;
  text-transform: uppercase;
}

.sidebar-toggle {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: #C7C7CC;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.sidebar-toggle:hover {
  background: #F0F0F2;
  color: #8E8E93;
}

/* ── Conversation List ── */
.conv-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px 10px;
}

.conv-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.15s;
  margin-bottom: 2px;
}
.conv-item:hover {
  background: #F5F5F7;
}
.conv-item.active {
  background: #EBF4FF;
}

.conv-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: #F0F0F5;
  color: #8E8E93;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.conv-item.active .conv-icon {
  background: #D6EAFF;
  color: #5B9BD5;
}

.conv-title {
  font-size: 13px;
  font-weight: 500;
  color: #1D1D1F;
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.conv-meta {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}
.conv-count {
  font-size: 11px;
  color: #AEAEB2;
  min-width: 18px;
  text-align: center;
}
.conv-del {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: #C7C7CC;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
  opacity: 0;
}
.conv-item:hover .conv-del {
  opacity: 1;
}
.conv-del:hover {
  color: #FF3B30 !important;
  background: #FFF0EF;
}

.conv-empty {
  color: #AEAEB2;
  font-size: 13px;
  text-align: center;
  padding: 40px 0;
}

/* ── Sidebar Footer ── */
.sidebar-footer {
  padding: 12px 14px;
  border-top: 1px solid rgba(0,0,0,0.05);
  flex-shrink: 0;
}
.new-chat-btn {
  width: 100%;
  padding: 10px 16px;
  border-radius: 10px;
  border: 1px solid #E8E8ED;
  background: #FFFFFF;
  color: #1D1D1F;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  transition: all 0.15s;
}
.new-chat-btn:hover {
  background: #F5F5F7;
  border-color: #D1D1D6;
}

/* ── Sidebar Overlay (mobile) ── */
.sidebar-overlay {
  display: none;
}

/* ── Main ── */
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: transparent;
  position: relative;
}

/* ── Top Bar ── */
.topbar {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 60px;
  background: rgba(255,255,255,0.72);
  -webkit-backdrop-filter: blur(20px);
  backdrop-filter: blur(20px);
  border-bottom: 1px solid rgba(0,0,0,0.06);
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.topbar-menu {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  border: none;
  background: transparent;
  color: #8E8E93;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.topbar-menu:hover {
  background: #F0F0F2;
  color: #1D1D1F;
}

.topbar-title {
  font-size: 17px;
  font-weight: 600;
  color: #1D1D1F;
  letter-spacing: -0.2px;
  white-space: nowrap;
}

.topbar-models {
  font-size: 11px;
  color: #AEAEB2;
  font-family: "SF Mono", SFMono-Regular, Consolas, monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.topbar-btn {
  padding: 7px 16px;
  border-radius: 8px;
  border: 1px solid #E8E8ED;
  background: #FFFFFF;
  color: #1D1D1F;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  line-height: 1.4;
  white-space: nowrap;
}
.topbar-btn:hover {
  background: #F5F5F7;
  border-color: #D1D1D6;
}

.topbar-icon-btn {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  border: none;
  background: transparent;
  color: #8E8E93;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.topbar-icon-btn:hover {
  background: #F0F0F2;
  color: #1D1D1F;
}

.kb-badge {
  display: inline-block;
  margin-left: 5px;
  padding: 0 7px;
  border-radius: 10px;
  font-size: 11px;
  background: #5B9BD5;
  color: #FFFFFF;
  font-weight: 500;
}

/* ── Rerank toggle (Apple-style switch) ── */
.rerank-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  margin-left: 4px;
  white-space: nowrap;
}
.rerank-toggle input {
  display: none;
}

.rerank-track {
  width: 30px;
  height: 18px;
  border-radius: 10px;
  background: #E8E8ED;
  position: relative;
  transition: background 0.2s;
  flex-shrink: 0;
}
.rerank-toggle input:checked + .rerank-track {
  background: #5B9BD5;
}
.rerank-toggle input:disabled + .rerank-track {
  opacity: 0.4;
}

.rerank-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #FFFFFF;
  box-shadow: 0 1px 2px rgba(0,0,0,0.1);
  transition: left 0.2s;
}
.rerank-toggle input:checked + .rerank-track .rerank-thumb {
  left: 14px;
}

.rerank-label {
  font-size: 12px;
  color: #8E8E93;
}

/* ── Active Docs Bar ── */
.docs-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 24px;
  background: rgba(255,255,255,0.5);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid rgba(0,0,0,0.04);
  font-size: 12px;
  color: #8E8E93;
  flex-wrap: wrap;
  flex-shrink: 0;
}
.docs-bar svg {
  flex-shrink: 0;
}
.docs-bar-label {
  color: #8E8E93;
  white-space: nowrap;
}
.docs-tag {
  padding: 3px 10px;
  background: #F0F0F2;
  border-radius: 6px;
  color: #636366;
  font-size: 11px;
}
.docs-clear {
  margin-left: auto;
  padding: 3px 10px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: #AEAEB2;
  cursor: pointer;
  font-size: 11px;
  transition: color 0.15s;
}
.docs-clear:hover {
  color: #FF3B30;
}

/* ── Search Bar ── */
.search-bar {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 24px;
  background: rgba(255,255,255,0.72);
  -webkit-backdrop-filter: blur(16px);
  backdrop-filter: blur(16px);
  border-bottom: 1px solid rgba(0,0,0,0.05);
  margin: 0 auto;
  width: 100%;
  max-width: 960px;
}
.search-bar-icon {
  color: #AEAEB2;
  flex-shrink: 0;
}
.search-bar-input {
  flex: 1;
  border: none;
  padding: 6px 0;
  font-size: 13px;
  outline: none;
  background: transparent;
  color: #1D1D1F;
  font-family: inherit;
}
.search-bar-input::placeholder {
  color: #AEAEB2;
}
.search-bar-count {
  font-size: 11px;
  color: #5B9BD5;
  white-space: nowrap;
  flex-shrink: 0;
}
.search-bar-clear {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: #AEAEB2;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
  flex-shrink: 0;
}
.search-bar-clear:hover {
  background: #F0F0F2;
  color: #636366;
}

/* ── Chat Area ── */
.chat {
  flex: 1;
  overflow-y: auto;
  padding: 28px 24px 16px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  max-width: 960px;
  width: 100%;
  margin: 0 auto;
}

/* ── Empty State ── */
.chat-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
}
.chat-empty-icon {
  opacity: 0.6;
}
.chat-empty-text {
  font-size: 15px;
  color: #AEAEB2;
  font-weight: 400;
}

/* ── Messages ── */
.msg {
  display: flex;
  flex-direction: column;
  gap: 6px;
  animation: msgIn 0.25s ease-out;
}
@keyframes msgIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

.msg.user {
  align-items: flex-end;
}
.msg.assistant {
  align-items: flex-start;
}

.msg-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 4px;
}

.msg-author {
  font-size: 11px;
  font-weight: 600;
  color: #AEAEB2;
  letter-spacing: 0.2px;
}

.msg-del {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: #D1D1D6;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
  opacity: 0;
}
.msg:hover .msg-del {
  opacity: 1;
}
.msg-del:hover {
  color: #FF3B30 !important;
  background: #FFF0EF;
}

.msg-bubble {
  max-width: 76%;
  padding: 12px 18px;
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.msg.user .msg-bubble {
  background: #5B9BD5;
  color: #FFFFFF;
  border-radius: 18px;
  border-bottom-right-radius: 6px;
}

.msg.assistant .msg-bubble {
  background: rgba(255,255,255,0.85);
  -webkit-backdrop-filter: blur(10px);
  backdrop-filter: blur(10px);
  color: #1D1D1F;
  border-radius: 18px;
  border-bottom-left-radius: 6px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.03);
  border: 1px solid rgba(255,255,255,0.6);
}

.msg-bubble.thinking {
  font-size: 18px;
  letter-spacing: 2px;
  color: #AEAEB2;
  padding: 8px 20px;
  line-height: 1;
}

.dot {
  animation: dotPulse 1.4s infinite both;
}
.dot-2 { animation-delay: 0.2s; }
.dot-3 { animation-delay: 0.4s; }
@keyframes dotPulse {
  0% { opacity: 0.2; }
  20% { opacity: 1; }
  100% { opacity: 0.2; }
}

/* ── Retrieved ── */
.retrieved {
  margin-top: 4px;
  width: 100%;
}

.retrieved-toggle {
  padding: 5px 14px;
  border-radius: 8px;
  border: 1px solid rgba(0,0,0,0.06);
  background: rgba(255,255,255,0.7);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  color: #8E8E93;
  font-size: 12px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  transition: all 0.15s;
}
.retrieved-toggle:hover {
  border-color: rgba(0,0,0,0.1);
  background: rgba(255,255,255,0.85);
  color: #636366;
}

.retrieved-arrow {
  transition: transform 0.2s;
}
.retrieved-arrow.open {
  transform: rotate(90deg);
}

.retrieved-list {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.retrieved-item {
  padding: 12px 14px;
  background: rgba(255,255,255,0.75);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  border-radius: 10px;
  border: 1px solid rgba(255,255,255,0.4);
  box-shadow: 0 1px 3px rgba(0,0,0,0.03);
}

.retrieved-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.retrieved-source {
  font-size: 11px;
  font-weight: 600;
  color: #1D1D1F;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.retrieved-scores {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}

.score-tag {
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 5px;
  background: #F0F0F2;
  color: #8E8E93;
  white-space: nowrap;
}
.score-tag.is-rerank {
  background: #F5F0E8;
  color: #A08050;
}

.retrieved-bar {
  height: 3px;
  background: #F0F0F2;
  border-radius: 2px;
  overflow: hidden;
  margin-bottom: 6px;
}
.retrieved-fill {
  height: 100%;
  border-radius: 2px;
  background: #5B9BD5;
  transition: width 0.4s ease;
}

.retrieved-text {
  font-size: 12px;
  color: #636366;
  line-height: 1.6;
  white-space: pre-wrap;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* ── Input Area ── */
.input-area {
  flex-shrink: 0;
  padding: 12px 24px 20px;
  max-width: 960px;
  width: 100%;
  margin: 0 auto;
}

.input-box {
  display: flex;
  align-items: center;
  gap: 0;
  background: rgba(255,255,255,0.8);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(255,255,255,0.5);
  border-radius: 14px;
  padding: 4px 4px 4px 18px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.04), 0 0 0 1px rgba(255,255,255,0.3);
  transition: border-color 0.2s, box-shadow 0.2s;
}
.input-box:focus-within {
  border-color: #5B9BD5;
  box-shadow: 0 2px 12px rgba(91,155,213,0.1);
}

.input-field {
  flex: 1;
  border: none;
  padding: 10px 0;
  font-size: 14px;
  outline: none;
  background: transparent;
  color: #1D1D1F;
  font-family: inherit;
}
.input-field::placeholder {
  color: #AEAEB2;
}
.input-field:disabled {
  opacity: 0.5;
}

.send-btn {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  border: none;
  background: #5B9BD5;
  color: #FFFFFF;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(91,155,213,0.25);
}
.send-btn:hover:not(:disabled) {
  background: #4A8BC2;
  transform: scale(1.05);
  box-shadow: 0 4px 14px rgba(91,155,213,0.35);
}
.send-btn:active:not(:disabled) {
  transform: scale(0.95);
}
.send-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* ── Modal ── */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0,0,0,0.15);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  animation: modalFadeIn 0.2s ease-out;
}
@keyframes modalFadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.modal {
  background: rgba(255,255,255,0.88);
  -webkit-backdrop-filter: blur(24px);
  backdrop-filter: blur(24px);
  border-radius: 16px;
  width: 560px;
  max-width: 90vw;
  max-height: 85vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 8px 40px rgba(0,0,0,0.1);
  border: 1px solid rgba(255,255,255,0.3);
  animation: modalSlideIn 0.2s ease-out;
}
@keyframes modalSlideIn {
  from { opacity: 0; transform: translateY(10px) scale(0.98); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
.modal-kb {
  width: 620px;
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px 16px;
  border-bottom: 1px solid rgba(0,0,0,0.06);
  flex-shrink: 0;
}
.modal-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #1D1D1F;
}
.modal-close {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  border: none;
  background: transparent;
  color: #AEAEB2;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}
.modal-close:hover {
  background: #F0F0F2;
  color: #1D1D1F;
}

.modal-body {
  padding: 18px 24px 24px;
  overflow-y: auto;
  flex: 1;
}

/* ── Upload ── */
.upload-tabs {
  display: flex;
  gap: 0;
  margin-bottom: 18px;
  background: #F0F0F2;
  border-radius: 10px;
  padding: 3px;
}
.upload-tabs button {
  flex: 1;
  padding: 8px 0;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #8E8E93;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}
.upload-tabs button.active {
  background: #FFFFFF;
  color: #1D1D1F;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}

.upload-file-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
}
.upload-file-row input[type="file"] {
  display: none;
}

.file-btn {
  padding: 8px 18px;
  border-radius: 10px;
  border: 1px solid #E8E8ED;
  background: #FFFFFF;
  color: #1D1D1F;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  line-height: 1.4;
}
.file-btn:hover {
  background: #F5F5F7;
  border-color: #D1D1D6;
}

.file-name {
  color: #8E8E93;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.upload-textarea {
  width: 100%;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid #E8E8ED;
  font-size: 13px;
  outline: none;
  resize: vertical;
  font-family: inherit;
  line-height: 1.6;
  color: #1D1D1F;
  transition: border-color 0.15s;
}
.upload-textarea:focus {
  border-color: #5B9BD5;
}

.upload-opts {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 16px;
}
.opt-group {
  background: rgba(255,255,255,0.5);
  border-radius: 10px;
  padding: 12px 14px;
  border: 1px solid rgba(0,0,0,0.04);
}
.opt-group-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: #636366;
  margin-bottom: 8px;
}
.opt-toggle {
  cursor: pointer;
  justify-content: space-between;
  margin-bottom: 0;
}
.opt-row {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}
.opt {
  display: flex;
  align-items: center;
  gap: 5px;
}
.opt label {
  color: #8E8E93;
  font-size: 11px;
  white-space: nowrap;
  min-width: 24px;
}
.opt select,
.opt input {
  padding: 5px 8px;
  border-radius: 6px;
  border: 1px solid #E8E8ED;
  background: #FAFAFA;
  color: #1D1D1F;
  font-size: 12px;
  outline: none;
  transition: border-color 0.15s;
}
.opt select:focus,
.opt input:focus {
  border-color: #5B9BD5;
}
.opt select { max-width: 96px; }
.opt input { max-width: 72px; }
.opt-hint {
  font-size: 11px;
  color: #AEAEB2;
  margin-top: 6px;
  padding-left: 2px;
}

/* ── Mini toggle switch ── */
.toggle-mini {
  display: flex;
  cursor: pointer;
}
.toggle-mini input { display: none; }
.toggle-mini-track {
  width: 28px;
  height: 16px;
  border-radius: 8px;
  background: #E8E8ED;
  position: relative;
  transition: background 0.2s;
}
.toggle-mini input:checked + .toggle-mini-track {
  background: #5B9BD5;
}
.toggle-mini-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #FFFFFF;
  box-shadow: 0 1px 2px rgba(0,0,0,0.1);
  transition: left 0.2s;
}
.toggle-mini input:checked + .toggle-mini-track .toggle-mini-thumb {
  left: 14px;
}

.btn-primary {
  padding: 10px 22px;
  border-radius: 10px;
  border: none;
  background: #5B9BD5;
  color: #FFFFFF;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  line-height: 1.4;
}
.btn-primary:hover:not(:disabled) {
  background: #4A8BC2;
}
.btn-primary:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn-primary.small {
  padding: 6px 14px;
  font-size: 12px;
}

.btn-text {
  padding: 6px 14px;
  border-radius: 8px;
  border: 1px solid #E8E8ED;
  background: #FFFFFF;
  color: #636366;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  line-height: 1.4;
}
.btn-text:hover {
  border-color: #D1D1D6;
  background: #F5F5F7;
}

.msg-error {
  padding: 10px 14px;
  background: #FFF0EF;
  color: #FF3B30;
  border-radius: 10px;
  font-size: 12px;
}
.msg-success {
  padding: 10px 14px;
  background: #F0FFF0;
  color: #34C759;
  border-radius: 10px;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
}

/* ── Chunks ── */
.chunks-section {
  margin-top: 16px;
  border-top: 1px solid #F0F0F2;
  padding-top: 16px;
}
.chunks-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  font-size: 13px;
  color: #636366;
}
.chunks-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.chunks-list {
  max-height: 280px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.chunk-item {
  display: flex;
  gap: 10px;
  padding: 12px;
  background: rgba(255,255,255,0.65);
  -webkit-backdrop-filter: blur(6px);
  backdrop-filter: blur(6px);
  border-radius: 10px;
  border: 1.5px solid rgba(255,255,255,0.3);
  transition: all 0.15s;
}
.chunk-item.selected {
  border-color: #5B9BD5;
  background: #EBF4FF;
}
.chunk-check {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  cursor: pointer;
  flex-shrink: 0;
}
.chunk-check input {
  margin-top: 3px;
}
.chunk-num {
  font-size: 11px;
  color: #636366;
  font-weight: 600;
  min-width: 26px;
  margin-top: 1px;
}
.chunk-text {
  font-size: 12px;
  color: #636366;
  line-height: 1.6;
  white-space: pre-wrap;
}

/* ── KB Modal ── */
.kb-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 20px;
}
.kb-stat {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  background: rgba(255,255,255,0.6);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  border-radius: 10px;
  font-size: 13px;
  color: #1D1D1F;
}
.kb-stat-wide {
  grid-column: 1 / -1;
}
.kb-stat-label {
  color: #8E8E93;
  font-size: 12px;
}
.kb-stat-value {
  font-weight: 600;
}
.mono {
  font-family: "SF Mono", SFMono-Regular, Consolas, monospace;
  font-size: 11px;
}

.kb-docs {
  margin-bottom: 14px;
}
.kb-docs-head {
  font-size: 13px;
  font-weight: 600;
  color: #636366;
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.kb-docs-hint {
  font-weight: 400;
  font-size: 11px;
  color: #AEAEB2;
}

.kb-doc {
  display: flex;
  align-items: flex-start;
  padding: 12px 14px;
  background: rgba(255,255,255,0.6);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  border-radius: 10px;
  margin-bottom: 6px;
  gap: 8px;
  transition: all 0.15s;
}
.kb-doc:hover {
  background: rgba(255,255,255,0.8);
}

.kb-doc-main {
  display: flex;
  gap: 10px;
  flex: 1;
  min-width: 0;
}
.kb-doc-check {
  padding-top: 2px;
}
.kb-doc-check input {
  cursor: pointer;
  width: 16px;
  height: 16px;
}

.kb-doc-info {
  flex: 1;
  min-width: 0;
}
.kb-doc-top {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.kb-doc-name {
  font-size: 13px;
  font-weight: 600;
  color: #1D1D1F;
}
.kb-doc-count {
  font-size: 11px;
  color: #AEAEB2;
}
.type-tag {
  font-size: 10px;
  padding: 1px 7px;
  border-radius: 5px;
  background: #F0F0F2;
  color: #8E8E93;
  text-transform: uppercase;
  font-weight: 500;
}

.kb-doc-desc {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 5px;
  font-size: 12px;
}
.kb-desc-text {
  color: #AEAEB2;
  cursor: pointer;
  transition: color 0.15s;
  line-height: 1.5;
}
.kb-desc-text:hover {
  color: #636366;
}
.desc-input {
  flex: 1;
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid #5B9BD5;
  font-size: 12px;
  outline: none;
  font-family: inherit;
}
.desc-edit {
  padding: 2px 4px;
  border: none;
  background: transparent;
  color: #D1D1D6;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: color 0.15s;
}
.desc-edit:hover {
  color: #636366;
}

.doc-del {
  padding: 4px 6px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: #C7C7CC;
  cursor: pointer;
  flex-shrink: 0;
  transition: all 0.15s;
  display: flex;
  align-items: center;
  justify-content: center;
}
.doc-del:hover {
  color: #FF3B30;
  background: #FFF0EF;
}

.kb-filter-note {
  padding: 8px 0;
  font-size: 12px;
  color: #AEAEB2;
  display: flex;
  align-items: center;
}

.kb-empty {
  color: #AEAEB2;
  font-size: 13px;
  text-align: center;
  padding: 30px 0;
}

.kb-foot {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
</style>

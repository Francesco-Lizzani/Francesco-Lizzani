// ── DOM Elements ────────────────────────────────────────────────────────────

const uploadArea = document.getElementById('upload-area');
const fileInput = document.getElementById('file-input');
const uploadProgress = document.getElementById('upload-progress');
const progressFill = document.getElementById('progress-fill');
const progressText = document.getElementById('progress-text');
const documentsList = document.getElementById('documents-list');
const btnClear = document.getElementById('btn-clear');
const promptInput = document.getElementById('prompt-input');
const charCount = document.getElementById('char-count');
const btnAnalyze = document.getElementById('btn-analyze');
const resultsSection = document.getElementById('results-section');
const resultsMeta = document.getElementById('results-meta');
const resultsBody = document.getElementById('results-body');
const loadingOverlay = document.getElementById('loading-overlay');
const btnCopy = document.getElementById('btn-copy');
const btnNew = document.getElementById('btn-new');

// ── State ───────────────────────────────────────────────────────────────────

let documents = [];
let lastRawAnswer = '';

// ── Upload: Drag & Drop ─────────────────────────────────────────────────────

uploadArea.addEventListener('click', () => fileInput.click());

uploadArea.addEventListener('dragover', (e) => {
    e.preventDefault();
    uploadArea.classList.add('drag-over');
});

uploadArea.addEventListener('dragleave', () => {
    uploadArea.classList.remove('drag-over');
});

uploadArea.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadArea.classList.remove('drag-over');
    const files = Array.from(e.dataTransfer.files).filter(f => f.name.toLowerCase().endsWith('.pdf'));
    if (files.length === 0) {
        showToast('Seleziona solo file PDF.', 'error');
        return;
    }
    uploadFiles(files);
});

fileInput.addEventListener('change', () => {
    if (fileInput.files.length > 0) {
        uploadFiles(Array.from(fileInput.files));
        fileInput.value = '';
    }
});

// ── Upload Logic ────────────────────────────────────────────────────────────

async function uploadFiles(files) {
    for (const file of files) {
        await uploadSingleFile(file);
    }
}

async function uploadSingleFile(file) {
    uploadProgress.hidden = false;
    progressFill.style.width = '10%';
    progressText.textContent = `Caricamento di ${file.name}...`;

    const formData = new FormData();
    formData.append('file', file);

    try {
        progressFill.style.width = '50%';

        const res = await fetch('/api/upload', {
            method: 'POST',
            body: formData,
        });

        progressFill.style.width = '90%';
        const data = await res.json();

        if (!res.ok) {
            showToast(data.error || 'Errore nel caricamento', 'error');
            return;
        }

        progressFill.style.width = '100%';
        progressText.textContent = `${file.name} caricato!`;

        documents.push(data.document);
        renderDocuments();
        updateAnalyzeButton();
        showToast(`${data.document.filename} caricato (${data.document.pages} pagine)`, 'success');
    } catch (err) {
        showToast('Errore di rete. Riprova.', 'error');
    } finally {
        setTimeout(() => {
            uploadProgress.hidden = true;
            progressFill.style.width = '0%';
        }, 1200);
    }
}

// ── Documents Rendering ─────────────────────────────────────────────────────

function renderDocuments() {
    if (documents.length === 0) {
        documentsList.innerHTML = '';
        btnClear.hidden = true;
        return;
    }

    btnClear.hidden = false;
    documentsList.innerHTML = documents.map((doc, i) => `
        <div class="doc-item">
            <div class="doc-info">
                <span class="doc-icon">&#128196;</span>
                <div>
                    <div class="doc-name">${escapeHtml(doc.filename)}</div>
                    <div class="doc-meta">${doc.pages} pagine &middot; ${formatChars(doc.chars)} caratteri</div>
                </div>
            </div>
        </div>
    `).join('');
}

btnClear.addEventListener('click', async () => {
    try {
        await fetch('/api/documents', { method: 'DELETE' });
    } catch (_) { /* ignore */ }
    documents = [];
    renderDocuments();
    updateAnalyzeButton();
});

// ── Prompt ───────────────────────────────────────────────────────────────────

promptInput.addEventListener('input', () => {
    charCount.textContent = `${promptInput.value.length} caratteri`;
    updateAnalyzeButton();
});

document.querySelectorAll('.suggestion').forEach(btn => {
    btn.addEventListener('click', () => {
        promptInput.value = btn.dataset.prompt;
        promptInput.dispatchEvent(new Event('input'));
        promptInput.focus();
    });
});

function updateAnalyzeButton() {
    btnAnalyze.disabled = documents.length === 0 || promptInput.value.trim().length === 0;
}

// ── Analyze ──────────────────────────────────────────────────────────────────

btnAnalyze.addEventListener('click', analyze);

promptInput.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !btnAnalyze.disabled) {
        analyze();
    }
});

async function analyze() {
    const prompt = promptInput.value.trim();
    if (!prompt || documents.length === 0) return;

    loadingOverlay.hidden = false;
    btnAnalyze.disabled = true;

    try {
        const res = await fetch('/api/analyze', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt }),
        });

        const data = await res.json();

        if (!res.ok) {
            showToast(data.error || 'Errore durante l\'analisi', 'error');
            return;
        }

        lastRawAnswer = data.answer;

        resultsMeta.textContent =
            `Modello: ${data.model} · Token input: ${data.usage.input_tokens.toLocaleString()} · Token output: ${data.usage.output_tokens.toLocaleString()}`;

        resultsBody.innerHTML = markdownToHtml(data.answer);
        resultsSection.hidden = false;
        resultsSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
        showToast('Errore di rete. Riprova.', 'error');
    } finally {
        loadingOverlay.hidden = true;
        updateAnalyzeButton();
    }
}

// ── Results Actions ──────────────────────────────────────────────────────────

btnCopy.addEventListener('click', async () => {
    try {
        await navigator.clipboard.writeText(lastRawAnswer);
        showToast('Copiato negli appunti!', 'success');
    } catch {
        showToast('Impossibile copiare.', 'error');
    }
});

btnNew.addEventListener('click', () => {
    resultsSection.hidden = true;
    promptInput.value = '';
    promptInput.dispatchEvent(new Event('input'));
    promptInput.focus();
    document.getElementById('prompt-section').scrollIntoView({ behavior: 'smooth' });
});

// ── Markdown → HTML (lightweight) ───────────────────────────────────────────

function markdownToHtml(md) {
    let html = escapeHtml(md);

    // Code blocks
    html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) => {
        return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Headers
    html = html.replace(/^#### (.+)$/gm, '<h4>$1</h4>');
    html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
    html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>');

    // Bold and italic
    html = html.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');

    // Horizontal rule
    html = html.replace(/^---$/gm, '<hr>');

    // Blockquotes
    html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>');

    // Unordered lists
    html = html.replace(/^[\-\*] (.+)$/gm, '<li>$1</li>');
    html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');

    // Ordered lists
    html = html.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');

    // Tables
    html = html.replace(/^\|(.+)\|$/gm, (match, inner) => {
        const cells = inner.split('|').map(c => c.trim());
        if (cells.every(c => /^[-:]+$/.test(c))) return '';
        const tag = 'td';
        return '<tr>' + cells.map(c => `<${tag}>${c}</${tag}>`).join('') + '</tr>';
    });
    html = html.replace(/((?:<tr>.*<\/tr>\n?)+)/g, '<table>$1</table>');

    // Paragraphs
    html = html.replace(/\n{2,}/g, '</p><p>');
    html = '<p>' + html + '</p>';

    // Clean up empty paragraphs
    html = html.replace(/<p>\s*<\/p>/g, '');
    html = html.replace(/<p>\s*(<h[1-4]>)/g, '$1');
    html = html.replace(/(<\/h[1-4]>)\s*<\/p>/g, '$1');
    html = html.replace(/<p>\s*(<pre>)/g, '$1');
    html = html.replace(/(<\/pre>)\s*<\/p>/g, '$1');
    html = html.replace(/<p>\s*(<ul>)/g, '$1');
    html = html.replace(/(<\/ul>)\s*<\/p>/g, '$1');
    html = html.replace(/<p>\s*(<table>)/g, '$1');
    html = html.replace(/(<\/table>)\s*<\/p>/g, '$1');
    html = html.replace(/<p>\s*(<blockquote>)/g, '$1');
    html = html.replace(/(<\/blockquote>)\s*<\/p>/g, '$1');
    html = html.replace(/<p>\s*(<hr>)/g, '$1');
    html = html.replace(/(<hr>)\s*<\/p>/g, '$1');

    return html;
}

// ── Utilities ────────────────────────────────────────────────────────────────

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatChars(n) {
    if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M';
    if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
    return n.toString();
}

function showToast(message, type = 'info') {
    const existing = document.querySelector('.toast');
    if (existing) existing.remove();

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    document.body.appendChild(toast);

    requestAnimationFrame(() => {
        requestAnimationFrame(() => toast.classList.add('show'));
    });

    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

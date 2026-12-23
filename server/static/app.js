const $ = (selector) => document.querySelector(selector)
const $$ = (selector) => [...document.querySelectorAll(selector)]
let students = []
let attendance = []
let cameraStream = null
let scanTimer = null
let selectedStudentId = null
let busyScan = false

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, { credentials: 'same-origin', ...options })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || 'Request failed.')
  return data
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char])
}
function initials(name) { return name.split(/\s+/).slice(0, 2).map((part) => part[0] || '').join('').toUpperCase() }
function formatTime(value) { return new Intl.DateTimeFormat('en', { hour: 'numeric', minute: '2-digit' }).format(new Date(value)) }
function showToast(message) {
  const toast = $('#toast')
  toast.textContent = message
  toast.classList.remove('hidden')
  clearTimeout(showToast.timer)
  showToast.timer = setTimeout(() => toast.classList.add('hidden'), 3500)
}
function setServerWarning(message = '') {
  const warning = $('#server-warning')
  warning.textContent = message
  warning.classList.toggle('hidden', !message)
}
async function loadData() {
  try {
    const [studentResult, attendanceResult] = await Promise.all([api('/students'), api('/attendance/today')])
    students = studentResult.students
    attendance = attendanceResult.attendance
    setServerWarning()
    renderDashboard()
  } catch (error) { setServerWarning(error.message) }
}
function renderDashboard() {
  const count = students.length
  const present = attendance.length
  $('#stat-students').textContent = String(count).padStart(2, '0')
  $('#stat-present').textContent = String(present).padStart(2, '0')
  $('#stat-absent').textContent = `${count - present} not checked in`
  $('#stat-rate').textContent = `${count ? Math.round((present / count) * 100) : 0}%`
  $('#stat-time').textContent = attendance[0] ? formatTime(attendance[0].marked_at) : '--:--'
  $('#stat-last').textContent = attendance[0]?.name || 'Awaiting first student'
  $('#nav-student-count').textContent = count
  $('#arrivals-kicker').textContent = `TODAY · ${present} CHECKED IN`
  $('#arrival-list').innerHTML = attendance.length ? attendance.slice(0, 6).map((entry, index) => `<div class="arrival-row"><div class="student-avatar avatar-${index % 5}">${escapeHtml(initials(entry.name))}</div><div class="arrival-info"><strong>${escapeHtml(entry.name)}</strong><span>${escapeHtml(entry.roll_number)} <i>·</i> ${escapeHtml(entry.class_name)}</span></div><span class="arrival-time">${escapeHtml(formatTime(entry.marked_at))}</span><span class="present-check">✓</span></div>`).join('') : emptyState('⌂', 'No arrivals yet', 'Check-ins will appear here as students arrive.')
  $('#overview-roster').innerHTML = studentTable(students.slice(0, 5))
  $('#student-count').innerHTML = `♙ ${count} students <span>·</span> Grade 8, Section B`
  renderStudentSearch()
  renderAttendanceSearch()
}
function emptyState(icon, title, detail) { return `<div class="empty-state"><div class="empty-icon">${icon}</div><strong>${title}</strong><span>${detail}</span></div>` }
function studentTable(list) {
  if (!list.length) return emptyState('♙', 'No students found', 'Add a student to start building your class roster.')
  const marked = new Set(attendance.map((entry) => entry.student_id))
  return `<table><thead><tr><th>STUDENT</th><th>STUDENT ID</th><th>CLASS</th><th>FACE PROFILE</th><th>TODAY</th><th></th></tr></thead><tbody>${list.map((student, index) => `<tr><td><div class="table-student"><div class="student-avatar avatar-${index % 5}">${escapeHtml(initials(student.name))}</div><strong>${escapeHtml(student.name)}</strong></div></td><td class="mono-cell">${escapeHtml(student.roll_number)}</td><td>${escapeHtml(student.class_name)}</td><td><span class="face-status ${student.has_face ? 'face-enrolled' : 'face-missing'}">${student.has_face ? '✓ Enrolled' : '◎ Not enrolled'}</span></td><td><span class="attendance-status ${marked.has(student.id) ? 'is-present' : 'is-absent'}"><i></i>${marked.has(student.id) ? 'Present' : 'Not checked in'}</span></td><td><div class="row-actions"><button class="icon-button" data-edit="${student.id}" title="Edit student">✎</button><button class="icon-button danger-action" data-delete="${student.id}" title="Remove student">⌫</button></div></td></tr>`).join('')}</tbody></table>`
}
function renderStudentSearch() {
  const query = ($('#student-search')?.value || '').toLowerCase()
  const filtered = students.filter((student) => `${student.name} ${student.roll_number} ${student.class_name}`.toLowerCase().includes(query))
  $('#student-roster').innerHTML = studentTable(filtered)
}
function renderAttendanceSearch() {
  const query = ($('#attendance-search')?.value || '').toLowerCase()
  const filtered = students.filter((student) => `${student.name} ${student.roll_number}`.toLowerCase().includes(query))
  const records = new Map(attendance.map((entry) => [entry.student_id, entry]))
  $('#attendance-count').innerHTML = `✓ ${attendance.length} present <span>·</span> ${students.length - attendance.length} not checked in`
  if (!filtered.length) { $('#attendance-roster').innerHTML = emptyState('▣', 'No students in this roster', 'Add students before taking attendance.'); return }
  $('#attendance-roster').innerHTML = `<table><thead><tr><th>STUDENT</th><th>STUDENT ID</th><th>STATUS</th><th>TIME</th><th>SOURCE</th><th></th></tr></thead><tbody>${filtered.map((student, index) => { const entry = records.get(student.id); return `<tr><td><div class="table-student"><div class="student-avatar avatar-${index % 5}">${escapeHtml(initials(student.name))}</div><strong>${escapeHtml(student.name)}</strong></div></td><td class="mono-cell">${escapeHtml(student.roll_number)}</td><td><span class="attendance-status ${entry ? 'is-present' : 'is-absent'}"><i></i>${entry ? 'Present' : 'Not checked in'}</span></td><td>${entry ? escapeHtml(formatTime(entry.marked_at)) : '--:--'}</td><td>${entry?.status === 'manual' ? 'Manual' : entry ? 'Camera' : '—'}</td><td>${entry ? '' : `<button class="text-button mark-button" data-mark="${student.id}">✓ Mark present</button>`}</td></tr>` }).join('')}</tbody></table>`
}
function navigate(section) {
  $$('.page-section').forEach((page) => page.classList.add('hidden'))
  $(`#section-${section}`).classList.remove('hidden')
  $$('.nav-item').forEach((item) => item.classList.toggle('nav-active', item.dataset.section === section))
  $('#breadcrumb').textContent = section[0].toUpperCase() + section.slice(1)
  $('#sidebar').classList.remove('sidebar-open')
}
function openStudent(student = null) {
  selectedStudentId = student?.id ?? null
  const form = $('#student-form')
  form.reset()
  form.elements.name.value = student?.name || ''
  form.elements.roll_number.value = student?.roll_number || ''
  form.elements.class_name.value = student?.class_name || 'Grade 8 · Section B'
  $('#dialog-title').textContent = student ? 'Edit student' : 'Add a student'
  $('#save-student').textContent = student ? 'Save changes →' : 'Add student →'
  $('.optional-label').textContent = student?.has_face ? 'ENROLLED' : 'OPTIONAL'
  $('#student-error').classList.add('hidden')
  $('#photo-preview').classList.add('hidden')
  $('#photo-placeholder').classList.remove('hidden')
  $('#student-modal').classList.remove('hidden')
}
function closeStudent() { $('#student-modal').classList.add('hidden') }
async function saveStudent(event) {
  event.preventDefault()
  const form = $('#student-form')
  const file = $('#photo-input').files[0]
  if (file && !$('#consent-checkbox').checked) {
    $('#student-error').textContent = 'Confirm appropriate consent before uploading a face photo.'
    $('#student-error').classList.remove('hidden')
    return
  }
  const body = new FormData(form)
  if ($('#consent-checkbox').checked) body.set('consent', 'true')
  $('#save-student').disabled = true
  try {
    await api(selectedStudentId ? `/students/${selectedStudentId}` : '/students', { method: selectedStudentId ? 'PUT' : 'POST', body })
    closeStudent()
    showToast(selectedStudentId ? 'Student details updated' : 'Student enrolled')
    await loadData()
  } catch (error) {
    $('#student-error').textContent = error.message
    $('#student-error').classList.remove('hidden')
  } finally { $('#save-student').disabled = false }
}
async function markPresent(studentId) {
  try {
    await api('/attendance/manual', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ student_id: Number(studentId) }) })
    showToast('Attendance marked present')
    await loadData()
  } catch (error) { showToast(error.message) }
}
async function deleteStudent(studentId) {
  const student = students.find((item) => item.id === Number(studentId))
  if (!student || !window.confirm(`Remove ${student.name} and their attendance records?`)) return
  try {
    await api(`/students/${studentId}`, { method: 'DELETE' })
    showToast(`${student.name} removed`)
    await loadData()
  } catch (error) { showToast(error.message) }
}
async function scanFrame() {
  const video = $('#camera-video')
  if (busyScan || video.readyState < 2) return
  busyScan = true
  try {
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d').drawImage(video, 0, 0)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.8))
    if (!blob) return
    const data = new FormData()
    data.append('frame', blob, 'camera.jpg')
    const result = await api('/attendance/recognize', { method: 'POST', body: data })
    if (result.matched) {
      showToast(`${result.student.name} ${result.already_marked ? 'is already checked in' : 'checked in'}`)
      await loadData()
    }
  } catch (error) {
    $('#camera-error').textContent = error.message
    $('#camera-error').classList.remove('hidden')
  } finally { busyScan = false }
}
async function startCamera() {
  $('#camera-error').classList.add('hidden')
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false })
    $('#camera-video').srcObject = cameraStream
    $('#camera-video').classList.remove('hidden')
    $('#camera-empty').classList.add('hidden')
    $('#camera-overlay').classList.remove('hidden')
    $('#camera-frame').classList.add('camera-active')
    $('#camera-status').classList.add('status-live')
    $('#camera-status').innerHTML = '<i></i>Scanning'
    scanTimer = setInterval(scanFrame, 1800)
  } catch { $('#camera-error').textContent = 'Camera access was blocked. Allow camera permission and try again.'; $('#camera-error').classList.remove('hidden') }
}
function stopCamera() {
  if (scanTimer) clearInterval(scanTimer)
  scanTimer = null
  cameraStream?.getTracks().forEach((track) => track.stop())
  cameraStream = null
  $('#camera-video').srcObject = null
  $('#camera-video').classList.add('hidden')
  $('#camera-empty').classList.remove('hidden')
  $('#camera-overlay').classList.add('hidden')
  $('#camera-frame').classList.remove('camera-active')
  $('#camera-status').classList.remove('status-live')
  $('#camera-status').innerHTML = '<i></i>Camera off'
}
async function initialize() {
  const now = new Date()
  const displayDate = new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(now)
  $('#header-date').textContent = displayDate
  $('#attendance-date-label').textContent = `${displayDate} · Grade 8, Section B`
  $('#attendance-date-display').textContent = displayDate
  $('#eyebrow-date').textContent = new Intl.DateTimeFormat('en', { month: 'long', day: 'numeric' }).format(now).toUpperCase()
  try {
    const { authenticated } = await api('/session')
    if (authenticated) {
      $('#login-view').classList.add('hidden')
      $('#app-view').classList.remove('hidden')
      await loadData()
    }
  } catch { $('#login-error').textContent = 'Python service is unavailable.'; $('#login-error').classList.remove('hidden') }
}
$('#login-form').addEventListener('submit', async (event) => {
  event.preventDefault()
  const button = event.currentTarget.querySelector('button')
  button.disabled = true
  try {
    await api('/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: $('#admin-password').value }) })
    $('#login-view').classList.add('hidden')
    $('#app-view').classList.remove('hidden')
    await loadData()
  } catch (error) { $('#login-error').textContent = error.message; $('#login-error').classList.remove('hidden') }
  finally { button.disabled = false }
})
$('#logout-button').addEventListener('click', async () => { stopCamera(); await api('/logout', { method: 'POST' }).catch(() => {}); $('#app-view').classList.add('hidden'); $('#login-view').classList.remove('hidden'); $('#admin-password').value = '' })
$('#start-camera').addEventListener('click', startCamera)
$('#stop-camera').addEventListener('click', stopCamera)
$('#refresh-button').addEventListener('click', loadData)
$('#attendance-refresh').addEventListener('click', loadData)
$('#student-search').addEventListener('input', renderStudentSearch)
$('#attendance-search').addEventListener('input', renderAttendanceSearch)
$('#student-form').addEventListener('submit', saveStudent)
$('#close-dialog').addEventListener('click', closeStudent)
$('#cancel-dialog').addEventListener('click', closeStudent)
$('#student-modal').addEventListener('click', (event) => { if (event.target === event.currentTarget) closeStudent() })
$('#photo-input').addEventListener('change', (event) => {
  const file = event.target.files[0]
  if (!file) return
  $('#photo-preview').src = URL.createObjectURL(file)
  $('#photo-preview').classList.remove('hidden')
  $('#photo-placeholder').classList.add('hidden')
})
$('#menu-button').addEventListener('click', () => $('#sidebar').classList.toggle('sidebar-open'))
$('#help-button').addEventListener('click', () => showToast('Local prototype: verify attendance and obtain appropriate consent.'))
document.addEventListener('click', (event) => {
  const nav = event.target.closest('[data-section], [data-nav]')
  if (nav) navigate(nav.dataset.section || nav.dataset.nav)
  const add = event.target.closest('[data-add-student]')
  if (add) openStudent()
  const edit = event.target.closest('[data-edit]')
  if (edit) openStudent(students.find((student) => student.id === Number(edit.dataset.edit)))
  const remove = event.target.closest('[data-delete]')
  if (remove) void deleteStudent(remove.dataset.delete)
  const mark = event.target.closest('[data-mark]')
  if (mark) void markPresent(mark.dataset.mark)
  if (event.target.closest('[data-export]')) window.location.assign('/api/attendance/export')
})
window.addEventListener('beforeunload', stopCamera)
void initialize()

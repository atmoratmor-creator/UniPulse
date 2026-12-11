import React, { useEffect, useRef, useState } from 'react';
import { BarChart3, Bot, Building2, ClipboardList, Download, FileText, Send } from 'lucide-react';
import { Alert, Hero, date, post, request } from './ui';
import { T, Print, useInterface } from './Interface';
import { englishAssistant } from './english';

const CERT_STATUS = { new: 'Запрошена', review: 'На проверке', issued: 'Готова', declined: 'Отклонена' };
const CERT_ACTION = { review: 'Взять на проверку', issued: 'Выпустить демообразец', declined: 'Отклонить' };
const CERT_TONE = { new: 'gray', review: 'amber', issued: 'green', declined: 'status-declined' };

export function Assistant({ staff = false, onCase, onDraft }) {
  const { t, language } = useInterface();
  const [entries, setEntries] = useState([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const prompts = staff ? ['Что у меня в очереди?', 'Какая карточка открыта дольше всего?', 'Сколько запросов справок?']
    : ['Не могу войти в UComplex', 'Мне нужна справка об обучении', 'Не пришла стипендия'];
  async function send(value) {
    const message = value.trim();
    if (message.length < 2 || busy) return;
    setText('');
    setError('');
    setEntries(current => [...current, { message }]);
    setBusy(true);
    try {
      const answer = await request(staff ? '/staff/assistant' : '/assistant', post({ message }));
      setEntries(current => [...current, { ...answer, input: message }]);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><h1><T>{"Ассистент UniPulse"}</T></h1>
      <p><Bot size={19} /> <T>{staff ? 'Подсказки по очереди вашего подразделения' : 'Подскажет, куда обратиться и что указать'}</T></p></div></div>
    <div className="upload-grid">
      <section className="panel detail-panel assistant-panel">
        <div className="chat-log" role="log" aria-label={t("Сообщения ассистента")}>
          <div className="chat-reply"><T>{staff ? 'Спросите про свою очередь или попросите найти самую старую открытую карточку.'
            : 'Опишите, что произошло или что вам нужно получить.'}</T></div>
          {entries.map((entry, index) => entry.message
            ? <div className="chat-user" key={index}><Print>{entry.message}</Print></div>
            : <div className="chat-reply" key={index}><p><Print>{language === 'en' ? englishAssistant(entry.text) : entry.text}</Print></p>
              {entry.route && <span className="badge green"><T>{entry.route.theme}</T> · <T>{entry.route.recipient}</T></span>}
              <div className="chat-link">
                {entry.case && onCase && <button className="text-button" onClick={() => onCase(entry.case)}><T>{entry.label}</T></button>}
                {entry.link === '#submit' && onDraft ? <button className="text-button" onClick={() => onDraft(entry.input)}><T>{entry.label}</T></button>
                  : entry.link && <a className="text-button" href={entry.link}><T>{entry.label}</T></a>}
              </div>
            </div>)}
          {busy && <div className="chat-reply" role="status"><T>{staff ? 'Смотрю очередь…' : 'Подбираю маршрут…'}</T></div>}
        </div>
        {error && <Alert>{error}</Alert>}
        <form className="chat-input" onSubmit={event => { event.preventDefault(); send(text); }}>
          <input aria-label={t("Сообщение ассистенту")} maxLength={1500} placeholder={t("Напишите сообщение")} value={text}
            onChange={event => setText(event.target.value)} />
          <button className="button primary" disabled={busy || text.trim().length < 2}><Send size={17} /><T>{" Отправить"}</T></button>
        </form>
      </section>
      <aside className="panel detail-panel example-prompts"><h2><T>{"Примеры вопросов"}</T></h2>
        {prompts.map(prompt => <button key={prompt} disabled={busy} className="button secondary" onClick={() => send(t(prompt))}><T>{prompt}</T></button>)}
      </aside>
    </div>
  </>;
}

function CertificateTimeline({ item }) {
  return <ol className="timeline">{item.history.map((event, index) => <li key={event.at + index}>
    <FileText size={15} /><div><strong><T>{CERT_STATUS[event.status]}</T></strong>{event.reason && <p className="muted">{event.reason}</p>}</div>
    <time><T>{date(event.at)}</T></time>
  </li>)}</ol>;
}

const savedCertKey = 'unipulse-certificate-code';
const codeFormat = /^[A-Za-z0-9_-]{32}$/;
const emptyCertificate = { first_name: '', last_name: '', patronymic: '', group: '', certificate_type: '' };
const certificateFields = [
  { name: 'first_name', label: 'Имя', autoComplete: 'given-name', maxLength: 50, placeholder: 'Амина' },
  { name: 'last_name', label: 'Фамилия', autoComplete: 'family-name', maxLength: 50, placeholder: 'Примерова' },
  { name: 'patronymic', label: 'Отчество', autoComplete: 'additional-name', maxLength: 50, placeholder: 'При наличии', optional: true },
  { name: 'group', label: 'Название группы', autoComplete: 'off', maxLength: 40, placeholder: 'БИ-24-1' },
];
function lastCode() { try { return localStorage.getItem(savedCertKey) || ''; } catch { return ''; } }
function saveCode(code) { try { localStorage.setItem(savedCertKey, code); } catch { /* code remains on screen */ } }

export function StudentCertificates() {
  const { t } = useInterface();
  const [types, setTypes] = useState([]);
  const [application, setApplication] = useState(emptyCertificate);
  const [code, setCode] = useState(lastCode);
  const [receipt, setReceipt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const nonce = useRef(null);
  useEffect(() => { request('/certificates/types').then(result => setTypes(result.types)).catch(err => setError(err.message)); }, []);
  function update(event) {
    const { name, value } = event.target;
    nonce.current = null;
    setApplication(current => ({ ...current, [name]: value }));
  }
  const complete = application.first_name.trim() && application.last_name.trim() &&
    application.group.trim() && application.certificate_type;
  async function order(event) {
    event.preventDefault();
    if (busy || !complete) return;
    setBusy(true);
    setError('');
    nonce.current ??= globalThis.crypto.randomUUID();
    try {
      const result = await request('/certificates', post({ ...application, request_id: nonce.current }));
      saveCode(result.tracking_code);
      setCode(result.tracking_code);
      setReceipt({ code: result.tracking_code, item: result.item });
      setApplication(emptyCertificate);
      nonce.current = null;
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function track(event) {
    event.preventDefault();
    const value = code.trim();
    setBusy(true);
    setError('');
    try {
      const { item } = await request('/certificates/track', post({ code: value }));
      saveCode(value);
      setReceipt({ code: value, item });
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function download() {
    setBusy(true);
    setError('');
    try {
      const response = await fetch('/api/certificates/document', post({ code: receipt.code }));
      if (!response.ok) throw new Error('Справка пока недоступна.');
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = 'unipulse-spravka-demo.pdf';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <>
    <Hero title="Справки"><T>{"Закажите справку об обучении. Запрос получит деканат, а статус будет доступен по коду."}</T></Hero>
    {error && <Alert>{error}</Alert>}
    <div className="upload-grid">
      <section className="panel detail-panel">
        <div className="panel-heading"><div className="icon-box"><FileText size={22} /></div>
          <div><h2><T>{"Запрос справки в деканат"}</T></h2><p><T>{"Сведения для справки об обучении"}</T></p></div></div>
        <form onSubmit={order}>
          <div className="form-row">{certificateFields.map(field => <label className="field" key={field.name}>
            <span><T>{field.label}</T></span>
            <input name={field.name} value={application[field.name]} onChange={update} maxLength={field.maxLength}
              autoComplete={field.autoComplete} placeholder={t(field.placeholder)} required={!field.optional} disabled={busy} />
          </label>)}</div>
          <label className="field"><span><T>{"Тип справки"}</T></span>
            <select aria-label={t("Тип справки")} name="certificate_type" value={application.certificate_type} onChange={update} required disabled={busy}>
              <option value="">{t("Выберите тип справки")}</option>
              {types.map(type => <option key={type.id} value={type.id}>{t(type.name)}</option>)}
            </select></label>
          <p className="muted cert-instruction"><T>{"Для показа можно использовать вымышленные данные. Деканат выпускает демообразец PDF."}</T></p>
          <button className="button primary" disabled={!complete || busy}><T>{"Запросить справку"}</T></button>
        </form>
      </section>
      <section className="panel detail-panel">
        <h2><T>{"Проверить готовность"}</T></h2>
        <form onSubmit={track}>
          <label className="field"><span><T>{"Код запроса справки"}</T></span><input value={code} autoComplete="off"
            onChange={event => setCode(event.target.value)} maxLength={64} placeholder={t("Вставьте код из подтверждения")} /></label>
          <button className="button secondary cert-instruction" disabled={busy || !codeFormat.test(code.trim())}><T>{"Проверить статус"}</T></button>
        </form>
      </section>
    </div>
    {receipt && <section className="panel detail-panel cert-result">
      <div className="split-heading"><div><span className="source-id">{receipt.item.id}</span><h2><T>{receipt.item.title}</T></h2></div>
        <span className={'badge ' + CERT_TONE[receipt.item.status]}><T>{receipt.item.label}</T></span></div>
      <p><T>{"Код запроса "}</T><code>{receipt.code}</code></p>
      <CertificateTimeline item={receipt.item} />
      {receipt.item.status === 'issued' && <button className="button primary" onClick={download} disabled={busy}>
        <Download size={17} /><T>{" Скачать демообразец PDF"}</T></button>}
    </section>}
  </>;
}

export function StaffCertificates({ selected }) {
  const { t } = useInterface();
  const [rows, setRows] = useState([]);
  const [opened, setOpened] = useState(selected || '');
  const [reason, setReason] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    request('/staff/certificates').then(data => setRows(data.items)).catch(err => setError(err.message));
  }, []);
  useEffect(() => { if (selected) setOpened(selected); }, [selected]);
  const item = rows.find(row => row.id === opened);
  async function advance(status) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await request('/staff/certificates/' + opened + '/status', post({ status, reason }));
      setRows(current => current.map(row => row.id === opened ? result.item : row));
      setNotice(status === 'issued' ? 'Демообразец готов к скачиванию' : 'Статус запроса обновлён');
      setReason('');
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><h1><T>{"Запросы справок"}</T></h1>
      <p><FileText size={17} /><T>{" Очередь деканата"}</T></p></div></div>
    {error && <Alert>{error}</Alert>}{notice && <Alert good>{notice}</Alert>}
    <div className="detail-grid">
      <section className="panel overview-panel">
        {rows.length ? <ul className="queue">{rows.map(row => <li key={row.id}>
          <span className="icon-box soft"><FileText size={19} /></span>
          <div className="queue-copy"><strong><T>{row.student.name}</T></strong>
            <p><Print>{row.student.group && row.student.group + ' · '}</Print><T>{row.title}</T></p><p>{row.id} · <T>{date(row.created)}</T></p></div>
          <span className={'badge ' + CERT_TONE[row.status]}><T>{row.label}</T></span>
          <button className="button secondary" onClick={() => { setOpened(row.id); setReason(''); setNotice(''); }}><T>{"Открыть"}</T></button>
        </li>)}</ul> : <div className="empty"><ClipboardList size={24} /><T>{" Запросов справок пока нет."}</T></div>}
      </section>
      {item && <section className="panel detail-panel route-panel">
        <span className="source-id">{item.id}</span><h2><T>{"Заявка на справку"}</T></h2>
        <dl className="cert-data">
          {item.student.first_name ? <>
            <dt><T>{"Имя"}</T></dt><dd>{item.student.first_name}</dd>
            <dt><T>{"Фамилия"}</T></dt><dd>{item.student.last_name}</dd>
            <dt><T>{"Отчество"}</T></dt><dd>{item.student.patronymic || 'Не указано'}</dd>
            <dt><T>{"Название группы"}</T></dt><dd>{item.student.group}</dd>
          </> : <>
            <dt><T>{"Студент"}</T></dt><dd><T>{item.student.name}</T></dd><dt><T>{"Программа"}</T></dt><dd>{item.student.program}</dd>
            <dt><T>{"Курс"}</T></dt><dd>{item.student.year}</dd><dt><T>{"Форма обучения"}</T></dt><dd>{item.student.form}</dd>
          </>}
          <dt><T>{"Тип справки"}</T></dt><dd><T>{item.title}</T></dd>
        </dl>
        <CertificateTimeline item={item} />
        {item.actions.includes('declined') && <label className="field"><span><T>{"Причина отказа"}</T></span>
          <input maxLength={500} value={reason} onChange={event => setReason(event.target.value)} placeholder={t("Только при отклонении")} /></label>}
        {item.actions.map(action => <button key={action} className={'button ' + (action === 'declined' ? 'secondary' : 'primary')}
          disabled={busy || (action === 'declined' && reason.trim().length < 4)} onClick={() => advance(action)}><T>{CERT_ACTION[action]}</T></button>)}
        {item.status === 'issued' && <a className="button primary" href={'/api/staff/certificates/' + item.id + '/document'}>
          <Download size={17} /><T>{" Скачать демообразец PDF"}</T></a>}
      </section>}
    </div>
  </>;
}

export function DepartmentStats() {
  const [stats, setStats] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { request('/staff/statistics').then(setStats).catch(err => setError(err.message)); }, []);
  function counters(items) {
    return <div className="status-grid">{items.map(row => <div className="panel stat" key={row.id}>
      <div><span><T>{row.label}</T></span><strong><Print>{row.count}</Print></strong></div></div>)}</div>;
  }
  return <>
    <div className="page-heading"><div><h1><T>{"Статистика подразделения"}</T></h1>
      <p><BarChart3 size={17} /> {stats?.name || 'Данные очереди'}</p></div></div>
    {error && <Alert>{error}</Alert>}
    {stats && <>
      <div className="split-heading status-heading"><h2><T>{"Рабочие карточки"}</T></h2><span className="badge gray"><Print>{stats.total}</Print><T>{" · сообщений: "}</T>{stats.messages}</span></div>
      {counters(stats.statuses)}
      <section className="panel detail-panel"><h2><T>{"Темы обращений"}</T></h2>
        {stats.themes.length ? <div className="department-bars">{stats.themes.map(row => <div key={row.label}>
          <span><T>{row.label}</T></span><div className="department-track"><i style={{ width: 100 * row.count / stats.themes[0].count + '%' }} /></div>
          <strong><Print>{row.count}</Print></strong></div>)}</div> : <p className="muted"><T>{"В подразделении ещё нет карточек."}</T></p>}
      </section>
      {stats.certificates && <div className="cert-result"><div className="split-heading status-heading">
        <h2><T>{"Справки об обучении"}</T></h2><a className="text-button" href="#certificates"><Building2 size={16} /><T>{" К очереди деканата"}</T></a></div>
        {counters(stats.certificates)}</div>}
    </>}
  </>;
}

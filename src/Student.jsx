import React, { useEffect, useState } from 'react';
import { Activity, Bot, Check, ChevronRight, Clock3, Copy, FileText, ListChecks, MapPin, MessageSquarePlus, RefreshCw, Send, ShieldCheck } from 'lucide-react';
import { Alert, Hero, STATUSES, Status, date, post, request } from './ui';
import { Assistant, StudentCertificates } from './Services';
import { T, Print, useInterface } from './Interface';

const storageKey = 'unipulse-my-appeals';
const supportKey = 'unipulse-confirmations';
const emptyForm = { text: '', building: '', room: '', occurred: '' };
const campusBuildings = ['Корпус 1', 'Корпус 2', 'Корпус 3', 'Кампус'];
const codeFormat = /^[A-Za-z0-9_-]{32}$/;

function savedCodes() {
  try { return JSON.parse(localStorage.getItem(storageKey) || '[]').filter(code => codeFormat.test(code)); }
  catch { return []; }
}

function rememberCode(code) {
  try { localStorage.setItem(storageKey, JSON.stringify([code, ...savedCodes().filter(item => item !== code)].slice(0, 100))); }
  catch { /* the receipt still shows a code that can be saved manually */ }
}

function supports() {
  try { return JSON.parse(localStorage.getItem(supportKey) || '{}'); }
  catch { return {}; }
}

function saveSupport(reference, value) {
  try { localStorage.setItem(supportKey, JSON.stringify({ ...supports(), [reference]: value })); }
  catch { /* a tracking code is still returned */ }
}

async function confirmIncident(candidate, draft) {
  const previous = supports()[candidate.reference];
  const nonce = previous?.nonce ?? globalThis.crypto.randomUUID();
  saveSupport(candidate.reference, { nonce, code: previous?.code });
  const result = await request('/appeals/confirm', post({ reference: candidate.reference, request_id: nonce, draft }));
  rememberCode(result.tracking_code);
  saveSupport(candidate.reference, { nonce, code: result.tracking_code });
  return result;
}

function Chart({ rows }) {
  const { t } = useInterface();
  const [open, setOpen] = useState('');
  const step = Math.max(1, Math.ceil(Math.max(...rows.map(item => item.count)) / 4));
  const ticks = [4, 3, 2, 1, 0].map(index => index * step);
  return <div className="chart">
    <div className="chart-axis" aria-hidden="true">{ticks.map(tick => <span key={tick}><Print>{tick}</Print></span>)}</div>
    <div className="chart-plot">
      <div className="chart-grid" aria-hidden="true">{ticks.map(tick => <i key={tick} />)}</div>
      <div className={'chart-bars ' + (rows.length > 14 ? 'dense' : '')}>
        {rows.map((row, index) => <div className="chart-slot" key={row.day}>
          <button type="button" className={'chart-bar ' + (open === row.day ? 'focused' : '')}
            style={{ '--height': 100 * row.count / ticks[0] + '%' }}
            aria-label={date(row.day) + t(', сообщений: ') + row.count} title={date(row.day) + ': ' + row.count}
            onClick={() => setOpen(row.day)}><span><Print>{row.count}</Print></span></button>
          <span className={'chart-date ' + (rows.length > 14 && index !== rows.length - 1 && index % 5 ? 'quiet' : '')}>
            <T>{date(row.day)}</T>
          </span>
        </div>)}
      </div>
    </div>
  </div>;
}

function CampusServices() {
  const services = [
    { href: '#certificates', name: 'Заказать справку', detail: 'Запрос в деканат и готовый PDF', icon: FileText },
    { href: '#mine', name: 'Мои обращения', detail: 'Статус и история обработки', icon: ListChecks },
    { href: '#assistant', name: 'Ассистент', detail: 'Поможет выбрать подразделение', icon: Bot },
  ];
  return <section className="campus-services" aria-labelledby="quick-services"><h2 id="quick-services"><T>{"Быстрый доступ"}</T></h2>
    {services.map(({ href, name, detail, icon: Icon }) =>
    <a className="campus-service" href={href} key={href}>
      <span className="icon-box"><Icon size={20} /></span>
      <span><strong><T>{name}</T></strong><small><T>{detail}</T></small></span>
      <ChevronRight size={17} />
    </a>)}</section>;
}

function Pulse() {
  const { t } = useInterface();
  const [days, setDays] = useState(7);
  const [building, setBuilding] = useState('');
  const [state, setState] = useState(null);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [chosen, setChosen] = useState(null);
  const [confirmed, setConfirmed] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    async function load() {
      try {
        const query = new URLSearchParams({ days, building });
        setState(await request('/pulse?' + query, { signal: controller.signal }));
        setError('');
      } catch (err) {
        if (err.name !== 'AbortError') setError(err.message);
      } finally { if (!controller.signal.aborted) setLoading(false); }
    }
    load();
    const interval = setInterval(load, 20000);
    return () => { controller.abort(); clearInterval(interval); };
  }, [days, building, revision]);
  async function confirm() {
    setConfirming(true);
    setConfirmError('');
    try {
      setConfirmed(await confirmIncident(chosen));
      setChosen(null);
      setRevision(current => current + 1);
    } catch (err) { setConfirmError(err.message); }
    finally { setConfirming(false); }
  }
  return <>
    <Hero rail={<CampusServices />} title="Пульс университета"
      action={<a className="button hero-action" href="#submit"><MessageSquarePlus size={18} /><T>{" Сообщить о проблеме"}</T></a>}><T>{"Посмотрите сообщения о сбоях в корпусах и их текущий статус. Выберите корпус или подайте новое обращение."}</T></Hero>
    <section className="pulse-controls" aria-label={t("Фильтры сводки")}>
      <label><MapPin size={17} /><select aria-label={t("Корпус")} value={building} onChange={event => setBuilding(event.target.value)}>
        <option value="">{t("Все корпуса и объекты")}</option>
        {state?.buildings.map(item => <option key={item.name} value={item.name}>{t(item.name)}</option>)}
      </select></label>
      <div className="segmented" aria-label={t("Период")}>
        {[7, 14, 30].map(period => <button key={period} aria-pressed={period === days} onClick={() => setDays(period)}><Print>{period}</Print><T>{" дней"}</T></button>)}
      </div>
      <button className="button secondary pulse-refresh" disabled={loading} onClick={() => setRevision(r => r + 1)}>
        <RefreshCw size={17} className={loading ? 'spin' : undefined} /><T>{" Обновить"}</T></button>
    </section>
    {error && <Alert>{error}</Alert>}
    {loading && !state && <div className="panel empty" role="status"><T>{"Загружаем сводку…"}</T></div>}
    {state && <>
      <section aria-labelledby="public-statuses">
        <div className="split-heading status-heading"><h2 id="public-statuses"><T>{"Карточки сбоев по статусам"}</T></h2>
          {state.has_demo_history && <span className="badge gray"><T>{"История смоделирована"}</T></span>}</div>
        <div className="status-grid" aria-busy={loading}>
        {Object.entries(STATUSES).map(([code, label]) => <div className="panel stat" key={code}>
          <div className={'case-marker status-' + code} /><div><span><T>{label}</T></span><strong>{state.statuses[code]}</strong></div>
        </div>)}
        </div>
      </section>
      <div className="pulse-grid">
        <section className="panel detail-panel">
          <div className="split-heading"><div><h2><T>{"Поступление сообщений"}</T></h2>
            <p className="muted"><T>{"Сообщений за период: "}</T><Print>{state.total}</Print></p></div>
            <span className="badge green"><Activity size={14} /> <Print>{days}</Print><T>{" дней"}</T></span></div>
          <Chart rows={state.days} />
        </section>
        <section className="panel detail-panel campus-panel">
          <h2><T>{"Корпуса и объекты"}</T></h2>
          <div className="campus-list">
            {state.buildings.map(item => <button key={item.name} aria-pressed={building === item.name}
              onClick={() => setBuilding(current => current === item.name ? '' : item.name)}>
              <MapPin size={16} /><span><T>{item.name}</T></span><strong><Print>{item.count}</Print></strong>
            </button>)}
            {!state.buildings.length && <p className="muted"><T>{"Пока нет сообщений с местоположением."}</T></p>}
          </div>
        </section>
      </div>
      <section className="panel detail-panel public-updates">
        <div className="split-heading"><div><h2><T>{"Последние обновления по сбоям"}</T></h2>
          <p className="muted"><T>{"Сводка показывает тип сбоя, объект и этап работы."}</T></p></div>
          <span className="muted refreshed"><Clock3 size={15} /> {state.updated_at.slice(11, 16)}</span></div>
        {confirmed && <div className="confirmation-strip" role="status">
          <Check size={19} /><div><strong><T>{"Подтверждение добавлено"}</T></strong>
          <p><T>{"Код отслеживания "}</T><code>{confirmed.tracking_code}</code></p></div><a className="text-button" href="#mine"><T>{"Мои обращения"}</T></a>
        </div>}
        {state.updates.length ? <ul>{state.updates.map((item, index) => <li key={item.title + item.last + index}>
          <span className="icon-box soft"><Activity size={18} /></span>
          <span className="public-update-title"><strong><T>{item.title}</T></strong><small>{item.confirm?.scope || item.location} · <T>{date(item.last)}</T>
            {item.confirmations > 0 && <T>{' · Подтверждений: ' + item.confirmations}</T>}</small></span>
          <div className="public-update-actions"><Status value={item.status} />
            {item.confirm && (supports()[item.confirm.reference]?.code ? <a className="text-button" href="#mine"><T>{"Подтверждено"}</T></a>
              : <button className="button secondary" disabled={confirming} onClick={() => {
                setChosen(item.confirm); setConfirmed(null); setConfirmError('');
              }}><T>{"У меня тоже"}</T></button>)}
          </div>
          {chosen && chosen.reference === item.confirm?.reference && <div className="confirm-inline">
            <p><T>{"Вы столкнулись с таким же сбоем? "}</T><strong><T>{chosen.title}</T> · <T>{chosen.scope}</T></strong></p>
            {confirmError && <Alert>{confirmError}</Alert>}
            <div className="inline-actions"><button className="button primary" onClick={confirm} disabled={confirming}><T>{"Подтвердить сбой"}</T></button>
              <button className="button secondary" onClick={() => setChosen(null)} disabled={confirming}><T>{"Отмена"}</T></button>
              <a className="text-button" href="#submit"><T>{"У меня другая проблема"}</T></a></div>
          </div>}
        </li>)}</ul> : <div className="empty"><T>{"За выбранный период сбоев в сводке нет."}</T></div>}
      </section>
    </>}
  </>;
}

function Intake({ draft, consumeDraft }) {
  const { t } = useInterface();
  const [form, setForm] = useState(() => ({ ...emptyForm, text: draft || '' }));
  useEffect(() => { if (draft) consumeDraft(); }, []);
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState(null);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const [requestId, setRequestId] = useState(null);
  const [matches, setMatches] = useState(null);
  const [matching, setMatching] = useState(false);
  function update(event) {
    setRequestId(null);
    setMatches(null);
    setForm(current => ({ ...current, [event.target.name]: event.target.value }));
  }
  async function findMatches() {
    setError('');
    setMatching(true);
    try { setMatches((await request('/appeals/matches', post(form))).items); }
    catch (err) { setError(err.message); }
    finally { setMatching(false); }
  }
  async function support(candidate) {
    setError('');
    setBusy(true);
    try { setReceipt(await confirmIncident(candidate, form)); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const nonce = requestId ?? globalThis.crypto?.randomUUID?.();
    setRequestId(nonce);
    setError('');
    setBusy(true);
    try {
      const result = await request('/appeals', post({ ...form, request_id: nonce }));
      rememberCode(result.tracking_code);
      setReceipt(result);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(receipt.tracking_code); setCopied(true); }
    catch { setCopied(false); }
  }
  return <>
    <Hero title="Сообщить о проблеме"><T>{"Опишите, что произошло. Если похожие сообщения уже поступали, UniPulse предложит рассмотреть их вместе."}</T></Hero>
    <div className="upload-grid">
      {receipt ? <section className="panel detail-panel receipt">
        <div className="panel-heading"><div className="icon-box soft"><Check size={23} /></div>
          <div><h2><T>{receipt.appeal.confirmation ? 'Подтверждение добавлено' : 'Обращение отправлено'}</T></h2><p className="source-id">{receipt.appeal.id}</p></div>
          <Status value={receipt.appeal.status} /></div>
        <p><T>{receipt.appeal.clarification ? 'По обращению есть вопрос. Ответьте на него в разделе «Мои обращения».'
          : 'Статус появится в разделе «Мои обращения».'}</T><T>{" Код поможет открыть обращение с другого устройства."}</T></p>
        <div className="tracking-code"><code>{receipt.tracking_code}</code>
          <button className="button secondary" onClick={copy}><Copy size={16} /> <T>{copied ? 'Скопировано' : 'Копировать'}</T></button></div>
        <a className="button primary" href="#mine"><T>{"Мои обращения"}</T></a>
      </section> : <form className="panel importer appeal-form" onSubmit={submit}>
        <h2><T>{"Новое обращение"}</T></h2>
        <label className="field"><span><T>{"Что произошло?"}</T></span>
          <textarea name="text" required minLength={10} maxLength={3000} rows={4}
            value={form.text} onChange={update} disabled={busy || matching}
            placeholder={t("Например, компьютер в аудитории не включается с начала пары.")} /></label>
        <div className="form-row">
          <label className="field"><span><T>{"Корпус или здание"}</T></span>
            <input name="building" list="appeal-buildings" maxLength={120} value={form.building} onChange={update}
              disabled={busy || matching} placeholder={t("Например, Главный корпус")} />
            <datalist id="appeal-buildings">
              {campusBuildings.map(building => <option key={building} value={t(building)} />)}
            </datalist></label>
          <label className="field"><span><T>{"Аудитория или помещение"}</T></span>
            <input name="room" maxLength={40} value={form.room} onChange={update} disabled={busy || matching} placeholder={t("Например, 305")} /></label>
        </div>
        <label className="field date-field"><span><T>{"Когда возникла проблема?"}</T></span>
          <input name="occurred" type="datetime-local" value={form.occurred} onChange={update} disabled={busy || matching} />
          <small><T>{"Московское время. Если поле пустое, фиксируем время подачи."}</T></small></label>
        {error && <Alert>{error}</Alert>}
        {matches && <div className="match-results" aria-live="polite"><h3><T>{"Похожие сбои"}</T></h3>
          {matches.length ? matches.map(item => <div key={item.reference} className="match-row">
            <div><strong><T>{item.title}</T></strong><p><T>{item.scope}</T> · <T>{item.reason}</T></p></div>
            {supports()[item.reference]?.code ? <a className="text-button" href="#mine"><T>{"Подтверждено"}</T></a>
              : <button type="button" className="button secondary" onClick={() => support(item)} disabled={busy}><T>{"У меня тоже"}</T></button>}
          </div>) : <p className="muted"><T>{"Подходящего сбоя пока нет. Можно отправить отдельное обращение."}</T></p>}
        </div>}
        <div className="import-footer"><span className="analysis-status" role={busy ? 'status' : undefined}>
          <ShieldCheck size={17} /> <T>{busy ? 'Сохраняем обращение…' : 'Обязательное поле — описание'}</T></span>
          <div className="inline-actions">
            <button type="button" className="button secondary" disabled={busy || matching || form.text.trim().length < 10}
              onClick={findMatches}><T>{matching ? 'Ищем совпадения…' : 'Найти похожие'}</T></button>
            <button className="button primary" disabled={busy || matching || form.text.trim().length < 10}><Send size={17} />
              <T>{busy ? 'Отправляем' : 'Отправить обращение'}</T></button></div></div>
      </form>}
      <aside className="upload-aside">
        <section className="panel detail-panel"><div className="icon-box soft"><MapPin size={23} /></div>
          <h2 className="stack-heading"><T>{"Место, время и признаки"}</T></h2>
          <p><T>{"Укажите, что именно не работает. Если знаете корпус, аудиторию или текст ошибки, добавьте их."}</T></p></section>
        <section className="format-panel"><h3><ShieldCheck size={19} /><T>{" Кто увидит текст"}</T></h3>
          <p><T>{"Доступ есть у ответственного подразделения и администратора. Статус можно проверить по коду."}</T></p></section>
      </aside>
    </div>
  </>;
}

function AuthorClarification({ item, onUpdate }) {
  const { t } = useInterface();
  const question = item.clarification;
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState(question.choices.length ? '' : 'other');
  const [other, setOther] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const customLabel = question.field === 'building' ? 'Корпус' : 'Аудитория';

  function edit() {
    const value = question.answer.value;
    setChoice(question.choices.includes(value) ? value : 'other');
    setOther(question.choices.includes(value) ? '' : value);
    setEditing(true);
  }

  async function submit(event) {
    event.preventDefault();
    setPending(true);
    setError('');
    try {
      const result = await request('/my-appeals/clarification', post({
        tracking_code: item.tracking_code, question_id: question.id, choice, other,
      }));
      onUpdate(result.item);
      setEditing(false);
    } catch (err) { setError(err.message); }
    finally { setPending(false); }
  }

  return <section className="followup author-clarification" aria-labelledby={question.id + '-prompt'}>
    <h3 id={question.id + '-prompt'}><T>{question.label}</T></h3>
    {question.answer && !editing ? <>
      <p role="status"><T>{"Ответ передан сотруднику. "}</T><strong><T>{question.answer.value}</T></strong></p>
      <div className="inline-actions">
        <button className="button secondary" onClick={edit}><T>{"Изменить ответ"}</T></button>
      </div>
    </> : <form onSubmit={submit}>
      <p className="muted"><T>{"Ответ поможет сотруднику проверить, относится ли обращение к известному сбою."}</T></p>
      {question.choices.length > 0 && <label className="field"><span><T>{"Ваш ответ"}</T></span>
        <select required disabled={pending} value={choice} onChange={event => setChoice(event.target.value)}>
          <option value="">{t("Выберите вариант")}</option>
          {question.choices.map(value => <option key={value} value={value}>{t(value)}</option>)}
          {question.custom && <option value="other">{t(question.field === 'building' ? 'Другой корпус' : 'Другая аудитория')}</option>}
        </select>
      </label>}
      {choice === 'other' && question.custom && <label className="field"><span><T>{customLabel}</T></span>
        <input required maxLength={120} value={other} disabled={pending} onChange={event => setOther(event.target.value)} />
      </label>}
      {error && <Alert>{error}</Alert>}
      <div className="inline-actions">
        <button className="button primary" disabled={pending || !choice || (choice === 'other' && !other.trim())}>
          <T>{pending ? 'Отправляем…' : 'Отправить ответ'}</T></button>
        {question.answer && <button type="button" className="button secondary" disabled={pending}
          onClick={() => { setEditing(false); setError(''); }}><T>{"Отмена"}</T></button>}
      </div>
    </form>}
  </section>;
}

function MyAppeals() {
  const { t } = useInterface();
  const [codes, setCodes] = useState(savedCodes);
  const [rows, setRows] = useState([]);
  const [code, setCode] = useState('');
  const [pending, setPending] = useState(Boolean(codes.length));
  const [error, setError] = useState('');
  const [responding, setResponding] = useState('');
  async function lookup(event) {
    event.preventDefault();
    const value = code.trim();
    if (!codeFormat.test(value)) { setError('Проверьте код отслеживания.'); return; }
    setPending(true);
    setError('');
    try {
      const result = await request('/my-appeals', post({ codes: [value] }));
      if (!result.items.length) throw new Error('Обращение по этому коду не найдено.');
      rememberCode(value);
      setCodes(current => [value, ...current.filter(item => item !== value)].slice(0, 100));
      setCode('');
    } catch (err) { setError(err.message); }
    finally { setPending(false); }
  }
  useEffect(() => {
    if (!codes.length) return;
    const controller = new AbortController();
    async function load() {
      try {
        const result = await request('/my-appeals', { ...post({ codes }), signal: controller.signal });
        setRows(result.items);
      } catch (err) { if (err.name !== 'AbortError') setError(err.message); }
      finally { if (!controller.signal.aborted) setPending(false); }
    }
    load();
    const interval = setInterval(load, 12000);
    return () => { controller.abort(); clearInterval(interval); };
  }, [codes]);
  function updateItem(item) {
    setRows(current => current.map(row => row.id === item.id ? item : row));
  }

  async function respond(item, answer) {
    setResponding(item.id);
    setError('');
    try {
      const result = await request('/my-appeals/feedback', post({
        tracking_code: item.tracking_code, round: item.followup.round, answer,
      }));
      updateItem(result.item);
    } catch (err) { setError(err.message); }
    finally { setResponding(''); }
  }
  return <>
    <div className="page-heading"><div><h1><T>{"Мои обращения"}</T></h1>
      <p><ListChecks size={17} /><T>{" Статус и история обработки"}</T></p></div><a className="button secondary" href="#submit"><T>{"Подать обращение"}</T></a></div>
    <section className="panel detail-panel tracking-lookup">
      <form onSubmit={lookup}>
        <label className="field"><span><T>{"Код отслеживания"}</T></span><input autoComplete="off" value={code}
          onChange={event => setCode(event.target.value)} placeholder={t("Вставьте код из подтверждения")} maxLength={64} /></label>
        <button className="button secondary" disabled={pending || !code.trim()}><T>{"Найти обращение"}</T></button>
      </form>
      {error && <Alert>{error}</Alert>}
    </section>
    {pending && !rows.length && <p className="inline-progress" role="status"><T>{"Загружаем статусы…"}</T></p>}
    {!pending && !rows.length && <div className="panel empty"><ListChecks size={25} />
      <strong><T>{"Пока нет сохранённых обращений"}</T></strong><span><T>{"Подайте новое или откройте уже поданное по коду."}</T></span></div>}
    <div className="my-list">{rows.map(item => <article className="panel detail-panel" key={item.id}>
      <div className="split-heading"><div><span className="source-id">{item.id}</span><h2><T>{item.title}</T></h2></div>
        <Status value={item.status} /></div>
      {item.clarification && <AuthorClarification key={item.clarification.id} item={item} onUpdate={updateItem} />}
      {!item.clarification && item.clarification_reviewed && <p className="muted"><T>{"Сотрудник рассмотрел уточнение."}</T></p>}
      <ol className="timeline">{item.timeline.map((event, index) => <li key={event.at + event.status + index}>
        <span className={'case-marker status-' + event.status} /><div><strong><T>{event.label}</T></strong>
          {event.reason && <p className="muted"><T>{event.reason}</T></p>}</div><time><T>{date(event.at)}</T></time></li>)}</ol>
      {item.followup && <div className="followup">
        <h3><T>{"Теперь работает?"}</T></h3>
        {item.followup.answer ? <p role="status"><T>{item.followup.answer === 'works'
          ? 'Подтверждение сохранено.' : 'Сотрудник получил сообщение, что сбой сохраняется.'}</T></p>
          : <><p className="muted"><T>{"Проверьте результат, когда будет возможность."}</T></p><div className="inline-actions">
            <button className="button secondary" disabled={Boolean(responding)} onClick={() => respond(item, 'works')}><T>{"Да, работает"}</T></button>
            <button className="button secondary" disabled={Boolean(responding)} onClick={() => respond(item, 'still_broken')}><T>{"Нет, сбой остался"}</T></button>
          </div></>}
      </div>}
    </article>)}</div>
  </>;
}

export default function Student({ section }) {
  const [draft, setDraft] = useState('');
  if (section === 'submit') return <Intake draft={draft} consumeDraft={() => setDraft('')} />;
  if (section === 'mine') return <MyAppeals />;
  if (section === 'assistant') return <Assistant onDraft={text => { setDraft(text); window.location.hash = '#submit'; }} />;
  if (section === 'certificates') return <StudentCertificates />;
  return <Pulse />;
}

import React, { useEffect, useState } from 'react';
import { ArrowLeft, Bell, Check, CircleHelp, ClipboardList, Layers3, LogOut, Search, ShieldCheck } from 'lucide-react';
import { ACTIONS, Alert, SourceCard, STATUSES, Status, date, post, request } from './ui';
import { Assistant, DepartmentStats, StaffCertificates } from './Services';
import ModelEvaluation from './Evaluation';
import { T, Print, useInterface } from './Interface';
import { englishAssistant } from './english';

function Login({ session, onLogin }) {
  const { t } = useInterface();
  const [role, setRole] = useState('admin');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try { onLogin(await request('/admin/login', post({ role, password }))); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="panel detail-panel login-panel">
    <div className="icon-box soft"><ShieldCheck size={24} /></div>
    <h1><T>{"Кабинет сотрудника"}</T></h1>
    <p><T>{"Войдите под ролью своего подразделения."}</T></p>
    <form onSubmit={submit}>
      <label className="field"><span><T>{"Роль"}</T></span><select aria-label={t("Роль")} value={role} onChange={e => setRole(e.target.value)}>
        {Object.entries(session.roles).map(([key, label]) => <option key={key} value={key}>{t(label)}</option>)}
      </select></label>
      <label className="field"><span><T>{"Пароль"}</T></span><input autoComplete="current-password" type="password" required
        value={password} onChange={e => setPassword(e.target.value)} /></label>
      {error && <Alert>{error}</Alert>}
      <button className="button primary" disabled={busy}><T>{busy ? 'Входим…' : 'Войти'}</T></button>
    </form>
  </section>;
}

function CaseList({ data, open, administrator }) {
  const { t } = useInterface();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('');
  const [page, setPage] = useState(0);
  const query = search.trim().toLowerCase();
  const cases = data.groups.filter(group => (!filter || group.status === filter) &&
    [group.title, group.location, group.department, group.recipient_label, ...group.ids]
      .some(value => String(value).toLowerCase().includes(query) || String(t(value)).toLowerCase().includes(query)));
  const start = page * 20;
  return <>
    <div className="page-heading"><div><h1><T>{"Рабочая очередь"}</T></h1><p><ClipboardList size={17} />
      <T>{administrator ? 'Карточки всех подразделений' : 'Карточки вашего подразделения'}</T></p></div></div>
    <div className="status-grid">
      {Object.entries(STATUSES).map(([code, label]) => <button key={code} className="panel stat stat-filter"
        aria-pressed={filter === code} onClick={() => { setFilter(filter === code ? '' : code); setPage(0); }}>
        <div className={'case-marker status-' + code} /><div><span><T>{label}</T></span><strong>{data.groups.filter(row => row.status === code).length}</strong></div>
      </button>)}
    </div>
    <section className="panel overview-panel">
      <div className="research-toolbar">
        <label className="search"><Search size={17} /><input aria-label={t("Поиск по обращениям")} placeholder={t("Тема, место или номер")}
          value={search} onChange={e => { setSearch(e.target.value); setPage(0); }} /></label>
        {filter && <button className="text-button" onClick={() => { setFilter(''); setPage(0); }}><T>{"Все статусы"}</T></button>}
      </div>
      <div className="table-scroll"><table className="overview-table">
        <thead><tr><th><T>{"Карточка"}</T></th><th><T>{"Сообщений"}</T></th><th><T>{"Подразделение"}</T></th><th><T>{"Статус"}</T></th></tr></thead>
        <tbody>{cases.slice(start, start + 20).map(group => <tr key={group.id}>
          <td><button className="row-title" onClick={() => open('case', group.id)}><T>{group.title}</T></button>
            <small><T>{group.location}</T> · <T>{date(group.updated || group.last)}</T></small></td>
          <td><strong className="count"><Print>{group.count}</Print></strong></td><td><T>{group.recipient_label}</T></td>
          <td><Status value={group.status} /></td>
        </tr>)}</tbody>
      </table></div>
      {!cases.length && <div className="empty"><T>{"Подходящих карточек нет."}</T></div>}
      {cases.length > 20 && <div className="pagination">
        <span>{start + 1}–{Math.min(start + 20, cases.length)}<T>{" из "}</T>{cases.length}</span>
        <div><button className="button secondary" disabled={!page} onClick={() => setPage(page - 1)}><T>{"Назад"}</T></button>
          <button className="button secondary" disabled={start + 20 >= cases.length} onClick={() => setPage(page + 1)}><T>{"Далее"}</T></button></div>
      </div>}
    </section>
    {data.mode && <p className="model-caption"><Layers3 size={15} />
      <T>{data.mode === 'model' ? 'Обращения анализирует локальная модель MiniLM' : 'Запасной режим анализа по словам и правилам'}</T></p>}
  </>;
}

function CaseCard({ group, administrator, roles, write, pending }) {
  const { t, language } = useInterface();
  const [note, setNote] = useState('');
  const [reason, setReason] = useState('');
  const [destination, setDestination] = useState('');
  const [why, setWhy] = useState('');
  const [explanation, setExplanation] = useState('');
  async function explain() {
    try {
      const answer = await request('/staff/assistant', post({ message: 'Почему выбран этот маршрут?', case_id: group.id }));
      setExplanation(answer.text);
    } catch (err) { setExplanation(err.message); }
  }
  return <>
    <div className="page-heading detail-heading">
      <div><span className="badge green"><T>{group.theme}</T></span><h1><T>{group.title}</T></h1><p><T>{group.location}</T></p></div>
      <Status value={group.status} />
    </div>
    <div className="detail-grid">
      <div className="detail-aside">
        <section className="panel detail-panel"><h2><T>{"Исходные обращения "}</T><span className="minor-count"><Print>{group.count}</Print></span></h2>
          <div className="sources">{group.sources.map(row => <SourceCard key={row.id} source={row} />)}</div>
          {group.decisions.length > 0 && <div className="decision-log"><h3><T>{"Уточнения"}</T></h3>
            {group.decisions.map(row => <div key={row.id}><span><span className="source-id">{row.source_id}</span> · {row.value}</span>
              {administrator && !['resolved','declined'].includes(group.status) && <button className="text-button" disabled={pending}
                onClick={() => write('/staff/questions/' + row.id + '/undo', {}, 'question')}><T>{"Отменить связь"}</T></button>}</div>)}</div>}
        </section>
        <section className="panel detail-panel why-panel"><h2><T>{"Основания анализа"}</T></h2>
          {group.criteria.map(reason => <p key={reason}><Check size={17} /> <T>{reason}</T></p>)}</section>
      </div>
      <aside className="detail-aside">
        {group.feedback?.length > 0 && <section className="panel detail-panel followup">
          <h2><T>{"Ответы после решения"}</T></h2>
          {group.feedback.map(item => <p key={item.source}><span className="source-id">{item.source}</span> · <T>{item.answer === 'works'
            ? 'Подтвердил, что работает' : 'Сообщил, что сбой остался'}</T></p>)}
        </section>}
        <section className="panel detail-panel route-panel"><h2><T>{"Работа по обращению"}</T></h2>
          <strong><T>{group.recipient_label}</T></strong><p><T>{group.action}</T></p>
          <button className="button secondary" onClick={explain}><T>{"Объяснить маршрут"}</T></button>
          {explanation && <p className="chat-reply" role="status"><Print>{language === 'en' ? englishAssistant(explanation) : explanation}</Print></p>}
          <label className="field"><span><T>{"Служебный комментарий"}</T></span><textarea placeholder={t("При необходимости")} rows={2}
            maxLength={500} value={note} disabled={pending} onChange={event => setNote(event.target.value)} /></label>
          {group.actions.includes('declined') && <label className="field"><span><T>{"Причина отклонения"}</T></span>
            <select aria-label={t("Причина отклонения")} value={reason} onChange={e => setReason(e.target.value)}>
              <option value="">{t("Выберите, если обращение нужно отклонить")}</option>
              <option value="unconfirmed">{t("Проблема не подтвердилась")}</option>
              <option value="incomplete">{t("Недостаточно сведений")}</option>
              <option value="outside_scope">{t("Вопрос вне ответственности университета")}</option>
            </select></label>}
          {group.actions.map(action => <button key={action} className={'button ' + (action === 'declined' ? 'secondary' : 'primary')}
            disabled={pending || (action === 'declined' && !reason)}
            onClick={async () => {
              if (await write('/staff/cases/' + group.id + '/status', { status: action, note, reason }, 'case')) {
                setNote('');
                setReason('');
              }
            }}>
            <T>{group.status === 'resolved' ? 'Вернуть в работу' : group.status === 'declined' ? 'Вернуть на проверку' : ACTIONS[action]}</T>
          </button>)}
        </section>
        {administrator && !['resolved', 'declined'].includes(group.status) && <section className="panel detail-panel route-panel">
          <h2><T>{"Передать карточку"}</T></h2><p><T>{"Сейчас отвечает "}</T><T>{group.recipient_label}</T>.</p>
          <label className="field"><span><T>{"Кому передать"}</T></span><select aria-label={t("Кому передать")} value={destination}
            onChange={event => setDestination(event.target.value)}>
            <option value="">{t("Выберите роль")}</option>
            {Object.entries(roles).filter(([role]) => role !== group.recipient).map(([role, label]) => <option key={role} value={role}>{t(label)}</option>)}
          </select></label>
          <label className="field"><span><T>{"Причина передачи"}</T></span><input value={why} onChange={event => setWhy(event.target.value)} maxLength={400} /></label>
          <button className="button secondary" disabled={pending || !destination || why.trim().length < 3}
            onClick={async () => {
              if (await write('/staff/cases/' + group.id + '/assign', { role: destination, reason: why }, 'case')) {
                setDestination('');
                setWhy('');
                setExplanation('');
              }
            }}><T>{"Передать подразделению"}</T></button>
          {group.assignments?.length > 0 && <p className="muted">
            <T>{group.assignments.at(-1).from}</T> → <T>{group.assignments.at(-1).to}</T> · <Print>{group.assignments.at(-1).reason}</Print></p>}
        </section>}
        {group.events.length > 0 && <section className="panel detail-panel">
          <h2><T>{"История статусов"}</T></h2>
          <ol className="timeline staff-timeline">{group.events.slice().reverse().map((event, index) => <li key={event.at + index}>
            <div className={'case-marker status-' + event.status} /><div><strong><T>{STATUSES[event.status]}</T></strong>
              {event.reason && <p><T>{event.reason}</T></p>}
              {event.note && <p className="muted"><Print>{event.note}</Print></p>}</div><time><T>{date(event.at)}</T></time></li>)}</ol>
        </section>}
      </aside>
    </div>
  </>;
}

function QuestionCard({ item, pending, write }) {
  const { t } = useInterface();
  const [choice, setChoice] = useState(item.author_response?.choice || '');
  const [other, setOther] = useState(item.author_response?.other || '');
  const [result, setResult] = useState(item.author_proposal || null);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState('');
  async function preview() {
    setResult(null);
    setError('');
    setWaiting(true);
    try {
      setResult(await request('/staff/questions/' + item.id + '/preview', post({ choice, other, revision: item.revision })));
    }
    catch (err) { setError(err.message); }
    finally { setWaiting(false); }
  }
  return <>
    <div className="page-heading detail-heading"><div><h1><T>{"Проверка связи"}</T></h1><p><T>{"Обращение "}</T>{item.source.id} · <T>{item.source.theme}</T></p></div>
      <Status value="review" /></div>
    <div className="detail-grid">
      <div className="detail-aside"><section className="panel detail-panel"><h2><T>{"Исходное обращение"}</T></h2><SourceCard source={item.source} /></section>
        <section className="panel detail-panel"><h2><T>{"Возможные связи"}</T></h2><p><T>{item.why}</T></p>
          <div className="candidates">{item.candidates.map(group => <details key={group.id}>
            <summary><span><strong><T>{group.title}</T></strong><small><T>{group.location}</T><T>{" · Сообщений: "}</T><Print>{group.count}</Print></small></span></summary>
            <div>{group.sources.map(row => <SourceCard key={row.id} source={row} />)}</div>
          </details>)}</div></section></div>
      <aside className="detail-aside"><section className="panel detail-panel clarify-panel">
        <div className="icon-box amber"><CircleHelp size={23} /></div><h2><T>{item.label}</T></h2>
        {item.author_response && <div className="author-reply">
          <span><T>{"Ответ автора · "}</T><T>{date(item.author_response.at)}</T></span><strong><T>{item.author_response.value}</T></strong>
        </div>}
        <label className="field"><span><T>{"Ответ сотрудника"}</T></span>
          <select aria-label={t("Ответ сотрудника")} value={choice} disabled={pending || waiting}
            onChange={e => { setChoice(e.target.value); setResult(null); }}>
            <option value="">{t("Выберите известный вариант")}</option>
            {item.choices.map(row => <option key={row.value} value={row.value}>{t(row.value)}</option>)}
            {item.field !== 'connectivity' && <option value="other">{t("Другой вариант")}</option>}
          </select></label>
        {choice === 'other' && <label className="field"><span><T>{"Уточнение"}</T></span><input maxLength={120} value={other}
          disabled={waiting || pending} onChange={e => { setOther(e.target.value); setResult(null); }} /></label>}
        {error && <Alert>{error}</Alert>}
        <button className="button secondary clarify-action" disabled={!choice || (choice === 'other' && !other.trim()) || pending || waiting}
          onClick={preview}><T>{"Проверить связь"}</T></button>
      </section>
      {result && <section className="panel detail-panel decision-panel">
        <h2><T>{result.target ? 'Предложенная группа' : 'Отдельное обращение'}</T></h2>
        <strong><T>{result.title}</T></strong><p><T>{result.location || result.explanation}</T></p>
        {result.target && <p><T>{"Сообщений в группе после подтверждения: "}</T><strong>{result.after}</strong></p>}
        <button className="button primary" disabled={pending}
          onClick={() => write('/staff/questions/' + item.id + '/confirm', {
            choice, other, target: result.target, revision: item.revision,
          }, 'case')}>
          <T>{result.target ? 'Подтвердить связь' : 'Сохранить отдельно'}</T></button></section>}
      </aside>
    </div>
  </>;
}

export default function Staff({ section }) {
  const { t } = useInterface();
  const [session, setSession] = useState(null);
  const [list, setList] = useState(null);
  const [inbox, setInbox] = useState([]);
  const [detail, setDetail] = useState(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [certificate, setCertificate] = useState('');
  useEffect(() => { request('/admin/session').then(setSession).catch(err => setError(err.message)); }, []);
  useEffect(() => {
    if (!session?.authenticated) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    request('/staff/cases', options).then(setList).catch(err => { if (err.name !== 'AbortError') setError(err.message); });
    function refresh() {
      request('/staff/inbox', options).then(data => setInbox(data.items)).catch(err => { if (err.name !== 'AbortError') setError(err.message); });
    }
    refresh();
    const timer = setInterval(refresh, 12000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [session?.role, session?.authenticated, section]);
  useEffect(() => { setDetail(null); setNotice(''); }, [section]);
  async function logout() {
    try {
      await request('/admin/logout', post());
      setList(null); setInbox([]); setDetail(null); setNotice(''); setError('');
      setSession(current => ({ ...current, authenticated: false, role: null }));
    } catch (err) { setError(err.message); }
  }
  async function open(kind, id, notification) {
    setError('');
    setNotice('');
    setPending(true);
    try {
      if (kind === 'certificate') {
        setCertificate(id);
        window.location.hash = '#certificates';
      } else {
        const data = await request('/staff/' + (kind === 'case' ? 'cases/' : 'questions/') + id);
        setDetail({ kind, data });
      }
      if (notification && !notification.read && notification.role === session.role) {
        await request('/staff/inbox/' + notification.id + '/read', post());
        setInbox(items => items.map(row => row.id === notification.id ? { ...row, read: true } : row));
      }
    } catch (err) { setError(err.message); }
    finally { setPending(false); }
  }
  async function write(path, payload, kind) {
    setError('');
    setNotice('');
    setPending(true);
    try {
      const data = await request(path, post(payload));
      setList(data.batch);
      setDetail({ kind, data: data.group || data.question });
      setNotice(kind === 'question' ? 'Связь отменена' : path.endsWith('/assign') ? 'Карточка передана'
        : path.endsWith('/status') ? 'Статус обновлён' : 'Уточнение сохранено');
      return true;
    } catch (err) { setError(err.message); return false; }
    finally { setPending(false); }
  }
  const setting = session?.authenticated && (
    <div className="staff-toolbar">
      <span><ShieldCheck size={17} /> <T>{session.roles[session.role]}</T></span>
      <nav aria-label={t("Рабочие разделы")}>
        <a href="#cases" aria-current={section === 'cases' ? 'page' : undefined}><T>{"Очередь"}</T></a>
        <a href="#inbox" aria-current={section === 'inbox' ? 'page' : undefined}><T>{"Входящие "}</T><span>{inbox.filter(row => !row.read).length}</span></a>
        <a href="#statistics" aria-current={section === 'statistics' ? 'page' : undefined}><T>{"Статистика"}</T></a>
        <a href="#assistant" aria-current={section === 'assistant' ? 'page' : undefined}><T>{"Ассистент"}</T></a>
        {['admin', 'dean'].includes(session.role) && <a href="#certificates"
          aria-current={section === 'certificates' ? 'page' : undefined}><T>{"Справки"}</T></a>}
        {session.role === 'admin' && <>
          <a href="#questions" aria-current={section === 'questions' ? 'page' : undefined}><T>{"Уточнения "}</T><span>{list?.questions.length || 0}</span></a>
          <a href="#evaluation" aria-current={section === 'evaluation' ? 'page' : undefined}><T>{"Проверка модели"}</T></a>
        </>}
      </nav><button className="text-button" onClick={logout}><LogOut size={16} /><T>{" Выйти"}</T></button>
    </div>
  );
  return <>
    {setting}{error && <Alert>{error}</Alert>}
    {!session && !error && <p className="inline-progress"><T>{"Проверяем вход…"}</T></p>}
    {session && !session.authenticated && <Login session={session} onLogin={setSession} />}
    {session?.authenticated && (!list || pending && !detail) && <p className="inline-progress" role="status"><T>{"Загружаем рабочие данные…"}</T></p>}
    {session?.authenticated && detail && <>
      <button className="back" onClick={() => { setDetail(null); setNotice(''); setError(''); }}><ArrowLeft size={17} /><T>{" К списку"}</T></button>
      {notice && <Alert good>{notice}</Alert>}
      {detail.kind === 'case' ? <CaseCard key={detail.data.id} group={detail.data}
        administrator={session.role === 'admin'} roles={session.roles} pending={pending} write={write} />
        : <QuestionCard key={detail.data.id + ':' + detail.data.revision} item={detail.data} pending={pending} write={write} />}
    </>}
    {session?.authenticated && list && !detail && section === 'cases' &&
      <CaseList data={list} open={open} administrator={session.role === 'admin'} />}
    {session?.authenticated && !detail && section === 'statistics' && <DepartmentStats />}
    {session?.authenticated && !detail && section === 'evaluation' && session.role === 'admin' && <ModelEvaluation />}
    {session?.authenticated && !detail && section === 'assistant' && <Assistant staff onCase={id => open('case', id)} />}
    {session?.authenticated && !detail && section === 'certificates' && ['admin', 'dean'].includes(session.role) &&
      <StaffCertificates selected={certificate} />}
    {session?.authenticated && list && !detail && section === 'questions' && session.role === 'admin' && <>
      <div className="page-heading"><div><h1><T>{"Требуют уточнения"}</T></h1><p><T>{"Обращения, для которых пока не хватает данных о связи."}</T></p></div></div>
      <section className="panel overview-panel">{list.questions.length ? <ul className="queue">{list.questions.map(row => <li key={row.id}>
        <span className="icon-box amber"><CircleHelp size={20} /></span>
        <div className="queue-copy"><span className="source-id">{row.source_id}</span><p><T>{row.label}</T></p>
          {row.answered_at && <span className="badge green"><T>{"Автор ответил"}</T></span>}</div>
        <button className="button secondary" disabled={pending} onClick={() => open('question', row.id)}>
          <T>{row.answered_at ? 'Рассмотреть ответ' : 'Уточнить'}</T></button>
      </li>)}</ul> : <div className="empty"><T>{"Сейчас уточнений нет."}</T></div>}</section>
    </>}
    {session?.authenticated && list && !detail && section === 'inbox' && <>
      <div className="page-heading"><div><h1><T>{"Входящие уведомления"}</T></h1><p><Bell size={17} /><T>{" Новые обращения по маршруту подразделения"}</T></p></div></div>
      <section className="panel overview-panel">{inbox.length ? <ul className="queue">{inbox.map(row => <li key={row.id}>
        <span className={'icon-box ' + (row.read ? 'neutral' : 'soft')}>{row.read ? <Check size={19} /> : <Bell size={19} />}</span>
        <div className="queue-copy"><strong><T>{row.title}</T></strong><p><T>{row.recipient}</T> · <T>{date(row.date)}</T> · {row.id}</p></div>
        <button className="button secondary" disabled={pending}
          onClick={() => open(row.certificate ? 'certificate' : row.question ? 'question' : 'case', row.certificate || row.question || row.group, row)}><T>{"Открыть"}</T></button>
      </li>)}</ul> : <div className="empty"><T>{"Новых обращений во входящих пока нет."}</T></div>}</section>
    </>}
  </>;
}

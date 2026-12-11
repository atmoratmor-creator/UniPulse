import React, { useState } from 'react';
import { ClipboardCheck, Play } from 'lucide-react';
import { Alert, post, request } from './ui';
import { T, Print, useInterface } from './Interface';

const questionLabels = { building: 'Корпус', room: 'Аудитория', connectivity: 'Доступ к другим сайтам' };

function Comparison({ actual, expected, correct }) {
  const value = actual || 'Без уточнения';
  if (correct) return <T>{value}</T>;
  return <><strong className="evaluation-mismatch"><T>{value}</T></strong>
    <small><T>{"Ожидалось: "}</T><T>{expected || 'Без уточнения'}</T></small></>;
}

function EvaluationResults({ result }) {
  const { t } = useInterface();
  const [onlyDifferences, setOnlyDifferences] = useState(true);
  const metrics = [
    ['Верные темы', result.topics_ok, result.total],
    ['Верные маршруты', result.routes_ok, result.total],
    ['Верные из предложенных связей', result.links_correct, result.links_suggested],
    ['Найденные из нужных связей', result.links_correct, result.links_expected],
    ['Верные из нужных уточнений', result.questions_ok, result.questions_expected],
  ];
  const mismatched = new Set([...result.wrong_links, ...result.missed_links].flat());
  const rows = result.rows.filter(row => !onlyDifferences || !row.topic_ok || !row.route_ok
    || !row.question_ok || mismatched.has(row.id));

  return <>
    <div className="evaluation-grid" aria-label={t("Результаты проверки")}>
      {metrics.map(([label, correct, total]) => <div key={label} className="panel evaluation-metric">
        <strong><T>{total ? correct + ' из ' + total : '—'}</T></strong><span><T>{label}</T></span>
      </div>)}
    </div>
    <p className="muted"><T>{"Режим анализа: "}</T><T>{result.mode === 'model' ? 'MiniLM и правила' : 'Лексический анализ и правила'}</T><T>{" · Время прогона: "}</T>{result.milliseconds}<T>{" мс"}</T><T>{' · Лишних уточнений: '}</T>{result.questions_unneeded}</p>
    <section className="panel detail-panel evaluation-links">
      <h2><T>{"Ошибки объединения"}</T></h2>
      <p className="muted"><T>{"Связь считается для каждой пары обращений в одной группе."}</T></p>
      <p><strong><T>{"Ошибочные связи"}</T></strong> {result.wrong_links.map(pair => pair.join(' + ')).join(', ') || 'Нет'}</p>
      <p><strong><T>{"Пропущенные связи"}</T></strong> {result.missed_links.map(pair => pair.join(' + ')).join(', ') || 'Нет'}</p>
    </section>
    <section className="panel overview-panel evaluation-details">
      <div className="split-heading">
        <h2><T>{"Контрольные обращения"}</T></h2>
        <label><input type="checkbox" checked={onlyDifferences}
          onChange={event => setOnlyDifferences(event.target.checked)} /><T>{" Только расхождения"}</T></label>
      </div>
      {rows.length ? <div className="table-scroll"><table className="overview-table">
        <thead><tr><th scope="col"><T>{"Обращение"}</T></th><th scope="col"><T>{"Тема"}</T></th><th scope="col"><T>{"Кому направлено"}</T></th>
          <th scope="col"><T>{"Уточнение"}</T></th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.id}>
          <td><span className="source-id">{row.id}</span> <Print>{row.text}</Print>
            {(row.building || row.room) && <small>{[row.building, row.room && 'ауд. ' + row.room].filter(Boolean).join(' · ')}</small>}
            {mismatched.has(row.id) && <small className="evaluation-mismatch"><T>{"Расхождение в объединении"}</T></small>}</td>
          <td><Comparison actual={row.topic} expected={row.expected_topic} correct={row.topic_ok} /></td>
          <td><Comparison actual={row.role} expected={row.expected_role} correct={row.route_ok} /></td>
          <td><Comparison actual={questionLabels[row.question]} expected={questionLabels[row.expected_question]}
            correct={row.question_ok} /></td>
        </tr>)}</tbody>
      </table></div> : <p className="empty"><T>{"Расхождений в контрольном наборе нет."}</T></p>}
    </section>
  </>;
}

export default function ModelEvaluation() {
  const [result, setResult] = useState(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function run() {
    setPending(true);
    setError('');
    try { setResult(await request('/staff/evaluation', post())); }
    catch (err) { setError(err.message); }
    finally { setPending(false); }
  }

  return <>
    <div className="page-heading">
      <div><h1><T>{"Проверка модели"}</T></h1><p><ClipboardCheck size={17} /><T>{" Контрольный набор обращений"}</T></p></div>
      <button className="button primary" disabled={pending} onClick={run}>
        <Play size={17} /> <T>{pending ? 'Проверяем…' : 'Запустить проверку'}</T></button>
    </div>
    <p className="evaluation-intro muted"><T>{"Модель обрабатывает подготовленные примеры отдельно от рабочей очереди. Разметка используется после прогона для сравнения тем, маршрутов, связей и уточнений."}</T></p>
    {error && <Alert>{error}</Alert>}
    {pending && <p className="inline-progress" role="status"><T>{"Анализируем контрольные обращения…"}</T></p>}
    {result && <EvaluationResults result={result} />}
  </>;
}

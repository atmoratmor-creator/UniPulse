import React from 'react';
import { Activity, Check, CircleAlert, Clock3, MapPin } from 'lucide-react';
import { T, Print, useInterface } from './Interface';

export const STATUSES = { new: 'Принято', review: 'На проверке', active: 'В работе', resolved: 'Решено', declined: 'Отклонено' };
export const ACTIONS = { review: 'Взять на проверку', active: 'Взять в работу', resolved: 'Отметить решённым', declined: 'Отклонить' };

export async function request(path, options) {
  let response;
  try { response = await fetch('/api' + path, options); }
  catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Сбой сети. Повторите попытку.');
  }
  if (!response.headers.get('Content-Type')?.includes('application/json')) {
    throw new Error('Попробуйте повторить действие.');
  }
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Попробуйте повторить действие.');
  return data;
}

export function post(body = {}) {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

export function date(value) {
  if (!value) return 'Время не указано';
  const [day, hour] = value.split('T');
  if (day.startsWith('1900')) return hour?.slice(0, 5) || day;
  return day.slice(5).split('-').reverse().join('.') + (hour ? ' · ' + hour.slice(0, 5) : '');
}

export function Logo({ href }) {
  const { t } = useInterface();
  return <a className="logo" href={href} aria-label={t("Главная UniPulse")}>
    <span className="logo-mark"><Activity size={24} strokeWidth={2.3} /></span>
    <span><strong>UniPulse</strong><small><T>{"Сервисы кампуса"}</T></small></span>
  </a>;
}

export function Status({ value }) {
  return <span className={'badge status status-' + value}><T>{STATUSES[value] || value}</T></span>;
}

export function Alert({ children, good = false }) {
  return <div className={good ? 'alert good' : 'alert'} role={good ? 'status' : 'alert'}>
    {good ? <Check size={18} /> : <CircleAlert size={18} />} <span><T>{children}</T></span>
  </div>;
}

export function Hero({ title, children, action, rail }) {
  return <section className={'hero ' + (rail ? 'hero-home' : 'hero-section')}>
    <div className="hero-content">{rail && <span className="hero-overline"><T>{"Сервисы для студентов"}</T></span>}
      <h1><T>{title}</T></h1><p>{children}</p>{action}</div>
    {rail}
  </section>;
}

export function SourceCard({ source }) {
  return <article className="source-card">
    <div className="source-heading"><span className="source-id">{source.id}</span><span><Clock3 size={15} /> <T>{date(source.at)}</T></span></div>
    {source.channel === 'Подтверждение' && <span className="badge green"><T>{"Подтверждение сбоя"}</T></span>}
    <p>«<Print>{source.text}</Print>»</p>
    <div className="source-location"><MapPin size={16} />
      <T>{[source.building, source.room && 'ауд. ' + source.room].filter(Boolean).join(' · ') || 'Место не указано'}</T>
    </div>
  </article>;
}

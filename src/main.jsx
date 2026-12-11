import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, Bot, ExternalLink, FileText, ListChecks, LockKeyhole, MessageSquarePlus } from 'lucide-react';
import Staff from './Staff';
import Student from './Student';
import { Logo } from './ui';
import './styles.css';
import './campus.css';
import { InterfaceProvider, InterfaceSettings, T, useInterface } from './Interface';

const STAFF = window.location.pathname.replace(/\/$/, '') === '/admin';
const sections = STAFF ? ['cases', 'inbox', 'questions', 'statistics', 'assistant', 'certificates', 'evaluation']
  : ['pulse', 'submit', 'mine', 'assistant', 'certificates'];
function currentSection() {
  const hash = window.location.hash.slice(1);
  return sections.includes(hash) ? hash : sections[0];
}

function App() {
  const { t } = useInterface();
  const [section, select] = useState(currentSection);
  useEffect(() => {
    function onHashChange() { select(currentSection()); window.scrollTo(0, 0); }
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);
  return <>
    <header className="campus-header">
      <div className="utility-bar"><div className="page-width utility-inner">
        <span><T>{"ЧГУ имени А. А. Кадырова"}</T></span>
        <div className="utility-links">
          <a className="university-link" href="https://www.chesu.ru/" target="_blank" rel="noreferrer"><T>{"Сайт университета "}</T><ExternalLink size={13} /></a>
          {STAFF ? <a href="/"><Activity size={15} /><T>{" Студенческая сводка"}</T></a>
            : <a href="/admin"><LockKeyhole size={14} /><T>{" Для сотрудников"}</T></a>}
          <InterfaceSettings />
        </div>
      </div></div>
      <div className="page-width masthead">
        <Logo href={STAFF ? '/admin' : '/'} />
        {STAFF ? <span className="masthead-label"><LockKeyhole size={17} /><T>{" Кабинет сотрудника"}</T></span>
          : <nav className="site-nav campus-nav" aria-label={t("Студенческие разделы")}>
            <a href="#pulse" aria-current={section === 'pulse' ? 'page' : undefined}><Activity size={16} /><T>{" Сводка"}</T></a>
            <a href="#submit" aria-current={section === 'submit' ? 'page' : undefined}><MessageSquarePlus size={16} /><T>{" Подать обращение"}</T></a>
            <a href="#mine" aria-current={section === 'mine' ? 'page' : undefined}><ListChecks size={16} /><T>{" Мои обращения"}</T></a>
            <a href="#assistant" aria-current={section === 'assistant' ? 'page' : undefined}><Bot size={16} /><T>{" Ассистент"}</T></a>
            <a href="#certificates" aria-current={section === 'certificates' ? 'page' : undefined}><FileText size={16} /><T>{" Справки"}</T></a>
          </nav>}
      </div>
    </header>
    <main className="page-width main">{STAFF ? <Staff section={section} /> : <Student section={section} />}</main>
    <footer className="footer"><div className="page-width"><span>UniPulse</span><span><T>{"Прототип для хакатона"}</T></span></div></footer>
  </>;
}

createRoot(document.getElementById('root')).render(<InterfaceProvider><App /></InterfaceProvider>);

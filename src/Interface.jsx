import React, { createContext, useContext, useEffect, useState } from 'react';
import { toBraille } from './braille';
import { english } from './english';

const Interface = createContext(null);
const preferenceKey = 'unipulse-interface';
const buildingNames = { 'Корпус 1': 'Главный корпус', 'Корпус 2': 'Старый главный корпус' };

function russian(value) {
  if (typeof value !== 'string') return value;
  return value.split(' · ').map(part => Object.hasOwn(buildingNames, part) ? buildingNames[part] : part).join(' · ');
}

function readPreferences() {
  try {
    const value = JSON.parse(localStorage.getItem(preferenceKey));
    return { language: value?.language === 'en' ? 'en' : 'ru', braille: value?.braille === true };
  } catch {
    return { language: 'ru', braille: false };
  }
}

export function InterfaceProvider({ children }) {
  const [preferences, setPreferences] = useState(readPreferences);
  const { language, braille } = preferences;
  useEffect(() => {
    document.documentElement.lang = language;
    document.title = language === 'en' ? 'UniPulse — university help desk' : 'UniPulse — обращения университета';
    try { localStorage.setItem(preferenceKey, JSON.stringify(preferences)); }
    catch { /* Settings still apply in this tab. */ }
  }, [language, preferences]);
  return <Interface.Provider value={{
    language, braille, t: language === 'en' ? english : russian,
    setLanguage: value => setPreferences(current => ({ ...current, language: value })),
    toggleBraille: () => setPreferences(current => ({ ...current, braille: !current.braille })),
  }}>{children}</Interface.Provider>;
}

export function useInterface() {
  return useContext(Interface);
}

export function Print({ children }) {
  const { braille, language } = useInterface();
  if (!braille || (typeof children !== 'string' && typeof children !== 'number')) return children;
  const value = String(children);
  const spelling = toBraille(value, language);
  if (spelling === value) return value;
  return <>
    <span className="braille-print-original">{value}</span>
    <span className="braille-print-dots" aria-hidden="true">{spelling}</span>
  </>;
}

export function T({ children }) {
  const { t } = useInterface();
  return <Print>{t(children)}</Print>;
}

export function InterfaceSettings() {
  const { language, braille, t, setLanguage, toggleBraille } = useInterface();
  return <div className="interface-settings">
    <label className="interface-language">
      <span className="braille-print-original">{t('Язык интерфейса')}</span>
      <select value={language} onChange={event => setLanguage(event.target.value)}>
        <option value="ru" lang="ru">Русский</option>
        <option value="en" lang="en">English</option>
      </select>
    </label>
    <button type="button" className="braille-toggle" aria-pressed={braille} onClick={toggleBraille}>
      <span aria-hidden="true">⠿</span> {t('Брайль')}
    </button>
  </div>;
}

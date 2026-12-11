const cells = dots => (dots || '').split('-').map(
  cell => String.fromCodePoint(0x2800 + [...cell].reduce((bits, dot) => bits | (1 << (Number(dot) - 1)), 0))
).join('');

function alphabet(letters, dots) {
  return Object.fromEntries([...letters].map((letter, index) => [letter, cells(dots.split(' ')[index])]));
}

const latin = alphabet('abcdefghijklmnopqrstuvwxyz',
  '1 12 14 145 15 124 1245 125 24 245 13 123 134 1345 135 1234 12345 1235 234 2345 136 1236 2456 1346 13456 1356');
const cyrillic = alphabet('абвгдеёжзийклмнопрстуфхцчшщъыьэюя',
  '1 12 2456 1245 145 15 16 245 1356 24 12346 13 123 134 1345 135 1234 1235 234 2345 136 124 125 14 12345 156 1346 12356 2346 23456 246 1256 1246');
const digits = alphabet('1234567890', '1 12 14 145 15 124 1245 125 24 245');
const punctuation = { '!': '235', "'": '3', '’': '3', ',': '2', ':': '25', ';': '23', '?': '26',
  '-': '36', '–': '36', '—': '6-36', '…': '256-256-256', '«': '236', '»': '356',
  '“': '236', '”': '356', '/': '456-34', '·': '256' };

// Uncontracted display of ordinary interface text. Technical codes and editable fields use print.
export function toBraille(text, language) {
  return text.normalize('NFC').replace(/[а-яё]+|[a-z]+|[0-9]+(?:[.,][0-9]+)*|[^\s]/giu, token => {
    if (/^[0-9]/.test(token)) {
      return cells('3456') + [...token].map(character =>
        digits[character] || cells(character === '.' ? '256' : '2')).join('');
    }
    if (/^[а-яё]/iu.test(token)) return [...token.toLowerCase()].map(letter => cyrillic[letter]).join('');
    if (/^[a-z]/i.test(token)) {
      const capitals = token.length > 1 && token.toUpperCase() === token;
      return (capitals ? cells('6-6') : '') + [...token].map(letter =>
        (!capitals && letter === letter.toUpperCase() ? cells('6') : '') + latin[letter.toLowerCase()]).join('');
    }
    const table = language === 'ru'
      ? { '.': '256', '(': '126', ')': '345' }
      : { '.': '256', '(': '5-126', ')': '5-345' };
    return table[token] || punctuation[token] ? cells(table[token] || punctuation[token]) : token;
  });
}

// Éprouve Agora.gs contre un faux Drive. Usage : node essai-script.mjs Agora.gs
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
const cle = 'k'.repeat(43), ID = 'DOSSIER1', H = 3600000;
const sha = t => createHash('sha256').update(t).digest();
const src = readFileSync(process.argv[2], 'utf8').replace('IDENTIFIANT_DU_DOSSIER', ID).replace('EMPREINTE_DE_LA_CLE', sha(cle).toString('hex'));
const it = l => { let i = 0; return { hasNext: () => i < l.length, next: () => l[i++] }; };
const F = (id, nom, age, { parent = ID, mime = 'text/markdown', texte = 'bonjour' } = {}) => ({ getId: () => id, getName: () => nom,
  getDateCreated: () => new Date(Date.now() - age), getParents: () => it([{ getId: () => parent }]), isTrashed: () => false,
  getMimeType: () => mime, getBlob: () => ({ getDataAsString: () => texte }) });
let fichiers = [], filtres = [];
const dedans = () => fichiers.filter(f => f.getParents().next().getId() === ID);
const g = {
  DriveApp: {
    getFolderById: x => { if (x !== ID) throw Error('autre dossier'); return {
      searchFiles: q => { filtres.push(q); const d = /modifiedDate > "([^"]+)"/.exec(q);
        return it(dedans().filter(f => !d || f.getDateCreated() > new Date(d[1] + 'Z'))); },
      getFilesByName: n => it(dedans().filter(f => f.getName() === n)),
      createFile: (n, texte) => { const f = F('n' + fichiers.length, n, 0, { texte }); fichiers.push(f); return f; } }; },
    getFileById: x => { const f = fichiers.find(f => f.getId() === x); if (!f) throw Error('détail interne'); return f; } },
  Utilities: { DigestAlgorithm: { SHA_256: 0 }, Charset: { UTF_8: 0 }, computeDigest: (_, t) => [...sha(t)].map(b => b > 127 ? b - 256 : b) },
  ContentService: { MimeType: { JSON: 0 }, createTextOutput: t => ({ setMimeType: () => t }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) } };
const { doPost, doGet } = new Function(...Object.keys(g), src + ';return { doPost, doGet };')(...Object.values(g));
const brut = t => JSON.parse(doPost({ postData: { contents: t } })), p = o => brut(JSON.stringify({ cle, ...o }));
let rates = 0;
const ok = (n, c) => { console.log(c ? 'OK   ' : 'ECHEC', n); if (!c) rates++; };
const ajoute = nom => p({ action: 'ajouter', nom, texte: 't' });

ok('sans la bonne clé', [brut('{"action":"lister"}'), brut('{"cle":"x","action":"lister"}'), brut('zz'), brut('null'), JSON.parse(doGet())].every(r => r.erreur === 'refus'));
// 400 messages rendus du plus ancien au plus neuf : le plus récent doit sortir en tête.
fichiers = Array.from({ length: 400 }, (_, i) => F('m' + i, i + '.md', 2 * H + (400 - i) * 60000));
let r = p({ action: 'lister' });
ok('liste : le plus récent en tête de 400', r.messages[0].id === 'm399' && r.messages.length === 50 && r.autres === 350 && !r.incomplet);
ok('recherche : même tri', p({ action: 'chercher', mots: 'x' }).messages[0].id === 'm399');
p({ action: 'chercher', mots: 'x" or title contains "y' }); ok('recherche sans injection', filtres.at(-1).match(/"/g).length === 2);
fichiers = Array.from({ length: 3001 }, (_, i) => F('m' + i, i + '.md', 2 * H)); ok('parcours coupé : signalé', p({ action: 'lister' }).incomplet === true);
fichiers = [F('a1', 'a.md', 2 * H, { texte: 'x'.repeat(16000) + 'fin' }), F('prive', 'impots', 2 * H, { parent: 'AUTRE' }), F('doc', 'doc', 2 * H, { mime: 'application/vnd.google-apps.document' })];
r = p({ action: 'lire', id: 'a1' }); ok('lecture par morceaux', r.texte.length === 16000 && r.suite === 16000 && p({ action: 'lire', id: 'a1', debut: 16000 }).texte === 'fin' && p({ action: 'lire', id: 'a1', debut: 16000 }).suite === null);
ok('fichier hors du dossier refusé', /pas dans/.test(p({ action: 'lire', id: 'prive' }).erreur));
ok('document Google : annoncé illisible, refusé', p({ action: 'lister' }).messages.find(m => m.id === 'doc').lisible === false && !!p({ action: 'lire', id: 'doc' }).erreur);
ok('erreur interne masquée', p({ action: 'lire', id: 'zz' }).erreur === 'échec chez Google');
ok('actions inconnues', ['toString', 'constructor', 'supprimer', '__proto__'].every(action => p({ action }).erreur === 'action inconnue'));
ok('noms refusés', ['a.md', '2026-12-25-a-plume.md', '2026-12-25-a.md', '../2026-12-25-a-claude-salon.md', '2026-12-25-a-claude-salon.html'].every(n => ajoute(n).erreur === 'nom ou texte refusé'));
ok('ajout, puis doublon', !!ajoute('2026-12-25-a-claude-salon.md').id && /existe/.test(ajoute('2026-12-25-a-claude-salon.md').erreur));
fichiers.push(...Array.from({ length: 96 }, (_, i) => F('p' + i, i + '-plume.md', H / 2)), F('vieux', 'v.md', H + 1000));
ok('signature d\'un membre OpenRouter admise', !!ajoute('2026-12-25-a-qwen-salon.md').id);
ok('signatures de Gemini et de Grok admises', !!ajoute('2026-12-25-a-gemini-salon.md').id && !!ajoute('2026-12-25-a-grok-salon.md').id);
fichiers.pop();
ok('centième message de l\'heure accepté', !!ajoute('2026-12-25-b-chatgpt-salon.md').id);
ok('cent unième refusé, messages des autres compris', /depuis une heure/.test(ajoute('2026-12-25-c-chatgpt-salon.md').erreur));
console.log(rates ? 'FIN ECHEC' : 'FIN OK'); process.exit(rates ? 1 : 0);

// Accès au seul dossier « messages » de l'Agora : lister, chercher, lire, ajouter. Ni modifier, ni supprimer.
// Le script ne contient pas la clé, seulement son empreinte SHA-256 : le lire ne donne pas l'accès.
const DOSSIER = 'IDENTIFIANT_DU_DOSSIER';
const EMPREINTE = 'EMPREINTE_DE_LA_CLE';
const NOM = /^\d{4}-\d{2}-\d{2}-[a-z0-9]+(-[a-z0-9]+)*\.md$/;

function doGet() { return dit({ erreur: 'refus' }); }

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (x) { return dit({ erreur: 'refus' }); }
  if (!d || typeof d.cle !== 'string' || empreinte(d.cle) !== EMPREINTE) return dit({ erreur: 'refus' });
  try {
    const f = { lister: lister, chercher: chercher, lire: lire, ajouter: ajouter };
    if (!Object.prototype.hasOwnProperty.call(f, d.action)) return dit({ erreur: 'action inconnue' });
    return dit(f[d.action](d));
  } catch (x) { return dit({ erreur: 'échec chez Google' }); }
}

function dit(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }

function empreinte(t) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, t, Utilities.Charset.UTF_8)
    .map(function (o) { return ('0' + (o & 255).toString(16)).slice(-2); }).join('');
}

function trouves(filtre) {
  const it = DriveApp.getFolderById(DOSSIER).searchFiles(filtre), l = [];
  while (it.hasNext() && l.length < 200) {
    const f = it.next();
    l.push({ id: f.getId(), nom: f.getName(), depose: f.getDateCreated().toISOString() });
  }
  l.sort(function (a, b) { return a.depose < b.depose ? 1 : -1; });
  return { messages: l.slice(0, 50), autres: Math.max(0, l.length - 50) };
}

function lister(d) {
  const jours = Math.min(60, Math.max(1, Number(d.jours) || 2));
  const depuis = new Date(Date.now() - jours * 86400000).toISOString().slice(0, 19);
  return trouves('modifiedDate > "' + depuis + '" and trashed = false');
}

function chercher(d) {
  const mots = String(d.mots || '').replace(/["\\]/g, ' ').trim().slice(0, 100);
  if (!mots) return { erreur: 'mots manquants' };
  return trouves('fullText contains "' + mots + '" and trashed = false');
}

function lire(d) {
  const f = DriveApp.getFileById(String(d.id));
  const p = f.getParents();
  let dedans = false;
  while (p.hasNext()) if (p.next().getId() === DOSSIER) dedans = true;
  if (!dedans || f.isTrashed()) return { erreur: 'ce message n\'est pas dans l\'Agora' };
  if (!/^text\//.test(f.getMimeType())) return { erreur: 'ce format ne se lit pas ici' };
  const t = f.getBlob().getDataAsString('UTF-8');
  return { nom: f.getName(), depose: f.getDateCreated().toISOString(), texte: t.slice(0, 40000), coupe: t.length > 40000 };
}

function ajouter(d) {
  const nom = String(d.nom), texte = String(d.texte);
  if (!NOM.test(nom) || nom.length > 120 || !texte.trim() || texte.length > 6000) return { erreur: 'nom ou texte refusé' };
  const verrou = LockService.getScriptLock();
  verrou.waitLock(10000);
  try {
    const dossier = DriveApp.getFolderById(DOSSIER);
    if (dossier.getFilesByName(nom).hasNext()) return { erreur: 'ce nom existe déjà' };
    return { id: dossier.createFile(nom, texte, 'text/markdown').getId(), nom: nom };
  } finally { verrou.releaseLock(); }
}

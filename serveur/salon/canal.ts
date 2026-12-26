// Lancé par `canal`, dans le conteneur du salon : bun canal.ts <nom> <sujet ou vide> <creer|completer> <comptes>
// Crée le canal s'il n'existe pas, y met Xavier, les IA du serveur et toutes les IA du salon, réveil automatique compris.
// Passe par les fonctions du salon, au nom de Xavier : ses contrôles et son journal restent en place. Un canal déjà là n'est touché que si on demande « completer ».
import * as dbm from "/app/packages/db/src/client.ts";
import { addChannelMember, createChannel } from "/app/packages/engine/src/channels.ts";
import { createLocalKeyWrapper } from "/app/packages/engine/src/crypto.ts";
import { updateIntegrationApp } from "/app/packages/engine/src/integrations/apps.ts";
import { sql } from "/app/packages/db/src/index.ts";

const [nom, sujet, mode, comptes] = process.argv.slice(2);
// Les IA du serveur, une par ligne : nom|identifiant du compte de membre|identifiant de l'application.
const serveur = (comptes ?? "").trim().split("\n").map((l) => l.split("|"));
if (serveur.some((l) => l.length !== 3 || l.some((x) => !x))) throw new Error("/etc/salon/comptes-serveur est vide ou mal écrit : rien n'est fait");
if (!nom || !/^[a-z0-9][a-z0-9-]{1,40}$/.test(nom)) throw new Error("nom attendu : minuscules, chiffres et tirets");
if (["general", "agora"].includes(nom)) throw new Error(`#${nom} a ses propres réglages`);
const r = await (dbm as any).createDatabase({ url: process.env.DATABASE_URL });
const db = r.db ?? r;
const lignes = async (q: any): Promise<any[]> => { const x = await db.execute(q); return x.rows ?? x; };

// Xavier : le seul propriétaire, et celui qui a créé #general. Au moindre doute (deux espaces, deux propriétaires), on s'arrête.
const proprios = await lignes(sql`select org_id, user_id from organization_members where role = 'owner'`);
const generaux = await lignes(sql`select id, org_id, created_by_user_id as par from channels where name = 'general' and kind = 'channel' and archived_at is null and deleted_at is null`);
if (proprios.length !== 1 || generaux.length !== 1 || generaux[0].org_id !== proprios[0].org_id || generaux[0].par !== proprios[0].user_id)
  throw new Error("je ne reconnais pas à coup sûr l'espace et le compte de Xavier : rien n'est fait");
const { org_id: org, user_id: xavier } = proprios[0];
// Les IA du serveur, par identifiant connu : si l'une manque ou a changé de nom, on s'arrête avant d'écrire quoi que ce soit.
const personnes: any[] = [], apps: any[] = [];
for (const [n, compte, app] of serveur) {
  const [p] = await lignes(sql`select u.id, u.name from users u join channel_members m on m.user_id = u.id join organization_members o on o.user_id = u.id and o.org_id = ${org}
    where m.channel_id = ${generaux[0].id} and u.id = ${compte} and u.name = ${n}`);
  const [a] = await lignes(sql`select id, name from integration_apps where org_id = ${org} and id = ${app} and name = ${n}`);
  if (!p || !a) throw new Error(`${n} ne correspond plus à /etc/salon/comptes-serveur : rien n'est fait`);
  personnes.push(p); apps.push(a);
}
let [canal] = await lignes(sql`select id from channels where org_id = ${org} and name = ${nom} and kind = 'channel' and archived_at is null and deleted_at is null`);
const neuf = !canal;
if (!neuf && mode !== "completer") throw new Error(`#${nom} existe déjà : rien n'est changé. Pour y mettre toutes les IA, qui en liront les messages : --completer`);
if (neuf && mode === "completer") throw new Error(`#${nom} n'existe pas : rien à compléter`);
canal ??= await createChannel(db, xavier, org, { name: nom, topic: sujet ?? "" });

for (const p of personnes) await addChannelMember(db, xavier, org, canal.id, { userId: p.id });
const ias = await lignes(sql`select id, name from agents where org_id = ${org} and archived_at is null and deleted_at is null and builtin is null order by name`);
const dedans: string[] = [], refus: string[] = [];
for (const a of ias) {
  try { await addChannelMember(db, xavier, org, canal.id, { agentId: a.id, autoReply: true }); dedans.push(a.name); }
  catch (e: any) { refus.push(`${a.name} (${e?.message ?? "refus"})`); }
}
// Les IA du serveur lisent le salon par une application : elle garde ses canaux et reçoit celui-ci, en lecture.
const deps = { db, keyWrappers: [createLocalKeyWrapper(process.env.AGENTES_SECRET!)] } as any;
for (const a of apps) {
  const deja = await lignes(sql`select channel_id, can_post from integration_app_channels where app_id = ${a.id}`);
  if (deja.some((c) => c.channel_id === canal.id)) continue;
  await updateIntegrationApp(deps, xavier, org, a.id,
    { channels: [...deja.map((c) => ({ channelId: c.channel_id, canPost: c.can_post })), { channelId: canal.id, canPost: false }] } as any);
}
console.log(JSON.stringify({ canal: nom, neuf, ia: dedans, serveur: personnes.map((p) => p.name), lecture: apps.map((a) => a.name), refus }));
process.exit(0);

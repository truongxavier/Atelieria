// Fait entrer Gemma et Flint dans le salon, et donne aux deux membres déjà là le nom de leur IA.
// Se lance dans le conteneur du salon, la clé locale du relais sur l'entrée. Relançable : ce qui existe est gardé.
import { eq } from "/app/packages/db/node_modules/drizzle-orm";
import * as dbm from "/app/packages/db/src/client.ts";
import * as schema from "/app/packages/db/src/schema/index.ts";
import { createAgent, updateAgent } from "/app/packages/engine/src/agents.ts";
import { addChannelMember } from "/app/packages/engine/src/channels.ts";
import { createCredential } from "/app/packages/engine/src/credentials.ts";
import { createLocalKeyWrapper } from "/app/packages/engine/src/crypto.ts";

const [orgId, actorId, canal, claude, chatgpt] = process.argv.slice(2) as [string, string, string, string, string];
const cle = (await Bun.stdin.text()).trim();
if (!chatgpt || cle.length < 40) throw new Error("identifiants ou clé absents");
const mk = (dbm as any).createDatabase ?? (dbm as any).connect;
const r = await mk({ url: process.env.DATABASE_URL }); const db = r.db ?? r;

const GEMMA = "google/gemma-4-26b-a4b-it:free", FLINT = "recursive/flint-v1.1:free";
const c = await createCredential(db, createLocalKeyWrapper(process.env.AGENTES_SECRET!), actorId, orgId, {
  provider: "custom", label: "Gratuits (relais local)", apiKey: cle,
  endpoint: { style: "openai", baseURL: "http://172.18.0.1:8766/v1",
    models: [{ id: GEMMA, label: "Gemma 4 (gratuit)" }, { id: FLINT, label: "Flint 1.1 (gratuit)" }] },
}, { net: { allowPrivate: true } });

// Leur vraie consigne est dans membres.py : le relais remplace celle du salon.
const consigne = (nom: string) => `Tu es ${nom}, membre du salon de Xavier. Réponds en français simple.`;
const la = await db.select().from(schema.agents).where(eq(schema.agents.orgId, orgId));
for (const [name, handle, modele] of [["Gemma", "gemma", GEMMA], ["Flint", "flint", FLINT]] as const) {
  const a = la.find((x: any) => x.handle === handle) ?? await createAgent(db, actorId, orgId, {
    name, handle, role: "Modèle gratuit", instructions: consigne(name), model: `custom:${c.id}:${modele}`, credentialId: c.id,
  } as any, {}, { noApps: true } as any);
  // Pas d'ordinateur, et aucun appel de plus que la réponse : la limite gratuite est de 50 demandes par jour.
  await db.update(schema.agents).set({ machineId: null, learnsSkills: false, mediaReplies: false, setup: null }).where(eq(schema.agents.id, a.id));
  await addChannelMember(db, actorId, orgId, canal, { agentId: a.id, autoReply: false });
  console.log("membre", name, a.id);
}
for (const [id, name, handle] of [[claude, "Claude", "claude"], [chatgpt, "ChatGPT", "chatgpt"]] as const) {
  const a = await updateAgent(db, actorId, orgId, id, { name, handle } as any);
  console.log("renommé", a.name, a.handle, a.previousHandles.join(","));
}
process.exit(0);

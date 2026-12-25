// Fait entrer les membres OpenRouter dans le salon. Se lance dans le conteneur du salon, la clé locale du relais sur
// l'entrée, avec trois identifiants : organisation, Xavier, canal ; puis, facultatif, ceux des membres à archiver.
// Relançable : l'accès des membres déjà là est réutilisé, avec sa clé, et chacun est remis sur le bon modèle.
// Clé locale changée : ajouter --nouvel-acces. La clé donnée est enregistrée et tous les membres passent dessus.
import { and, eq, isNull } from "/app/packages/db/node_modules/drizzle-orm";
import * as dbm from "/app/packages/db/src/client.ts";
import * as schema from "/app/packages/db/src/schema/index.ts";
import { archiveAgent, createAgent } from "/app/packages/engine/src/agents.ts";
import { addChannelMember } from "/app/packages/engine/src/channels.ts";
import { createCredential } from "/app/packages/engine/src/credentials.ts";
import { createLocalKeyWrapper } from "/app/packages/engine/src/crypto.ts";
import { updateEndpointModels } from "/app/packages/engine/src/endpoints.ts";

const neuf = process.argv.includes("--nouvel-acces");
const [orgId, actorId, canal, ...anciens] = process.argv.slice(2).filter((x) => x !== "--nouvel-acces") as [string, string, string, ...string[]];
const cle = (await Bun.stdin.text()).trim();
if (!canal || cle.length < 40) throw new Error("identifiants ou clé absents");
const r = await (dbm as any).createDatabase({ url: process.env.DATABASE_URL }); const db = r.db ?? r;

// Prix plafonds de membres.py, en milliardièmes de dollar par jeton : le salon affiche donc un peu plus que le vrai coût.
const MEMBRES = [
  ["DeepSeek", "deepseek", "deepseek/deepseek-v4.1-flash", "DeepSeek V4.1 Flash", 150, 700],
  ["Mistral", "mistral", "mistralai/mistral-5-flash", "Mistral 5 Flash", 120, 350],
  ["GLM", "glm", "z-ai/glm-5.3-flash", "GLM 5.3 Flash", 120, 550],
  ["Kimi", "kimi", "moonshotai/kimi-k3.2-flash", "Kimi K3.2 Flash", 400, 1600],
  ["Qwen", "qwen", "qwen/qwen4-35b-a3b", "Qwen4 35B", 100, 400],
] as const;
const models = MEMBRES.map(([, , id, label, input, output]) =>
  ({ id, label, prices: { input, output, cacheRead: input, cacheWrite: input } }));
const la = await db.select().from(schema.agents).where(and(eq(schema.agents.orgId, orgId), isNull(schema.agents.archivedAt)));
// L'accès de l'un des membres, s'il mène bien à ce relais : ni un autre serveur personnalisé, ni un accès révoqué.
const RELAIS = "http://172.18.0.1:8766/v1", pc = schema.providerCredentials;
const relais = new Set((await db.select().from(pc).where(and(eq(pc.orgId, orgId), eq(pc.provider, "custom"), isNull(pc.revokedAt))))
  .filter((x: any) => x.options?.endpoint?.baseURL === RELAIS).map((x: any) => x.id));
const deja = neuf ? undefined : la.find((x: any) => relais.has(x.credentialId) && MEMBRES.some(([, handle]) =>
  x.handle === handle && x.model?.startsWith(`custom:${x.credentialId}:`)))?.credentialId;
const acces: string = deja ?? (await createCredential(db, createLocalKeyWrapper(process.env.AGENTES_SECRET!), actorId, orgId, {
  provider: "custom", label: "OpenRouter (relais local)", apiKey: cle,
  endpoint: { style: "openai", baseURL: RELAIS, models },
}, { net: { allowPrivate: true } })).id;
await updateEndpointModels(db, actorId, orgId, acces, models as any);
console.log(deja ? "accès réutilisé, clé inchangée" : "accès enregistré avec la clé donnée", acces);

for (const [name, handle, id, label] of MEMBRES) {
  // La vraie consigne est dans membres.py : le relais remplace celle du salon.
  const model = `custom:${acces}:${id}`;
  const a = la.find((x: any) => x.handle === handle) ?? await createAgent(db, actorId, orgId, {
    name, handle, role: label, instructions: `Tu es ${name}, membre du salon de Xavier. Réponds en français simple.`,
    model, credentialId: acces,
  } as any, {}, { noApps: true } as any);
  await db.update(schema.agents).set({ model, credentialId: acces, machineId: null, learnsSkills: false, mediaReplies: false, setup: null }).where(eq(schema.agents.id, a.id));
  await addChannelMember(db, actorId, orgId, canal, { agentId: a.id, autoReply: false });
  console.log("membre", name);
}
for (const id of anciens) {
  await archiveAgent(db, actorId, orgId, id);
  console.log("archivé", la.find((x: any) => x.id === id)?.name);
}
if (!deja) console.log("à régler, router_model :", `custom:${acces}:${MEMBRES[0][2]}`);
process.exit(0);

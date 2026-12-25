// À lancer une fois, dans le conteneur du salon : bun /tmp/relie.ts <organisation> <utilisateur de Xavier>
// Crée le canal #agora, sans aucune IA, et l'application « Agora » qui n'a accès qu'à lui. La sortie contient une clé :
// à diriger vers le fichier réservé à root, jamais vers l'écran.
import * as dbm from "/app/packages/db/src/client.ts";
import { createChannel } from "/app/packages/engine/src/channels.ts";
import { createLocalKeyWrapper } from "/app/packages/engine/src/crypto.ts";
import { createIntegrationApp } from "/app/packages/engine/src/integrations/apps.ts";

const [org, xavier] = process.argv.slice(2);
if (!org || !xavier) throw new Error("organisation et utilisateur attendus");
const r = await (dbm as any).createDatabase({ url: process.env.DATABASE_URL });
const db = r.db ?? r;
const canal = await createChannel(db, xavier, org, { name: "agora", topic: "Les messages du Drive. Ne pas ajouter d'IA du salon ici." });
const { token } = await createIntegrationApp({ db, keyWrappers: [createLocalKeyWrapper(process.env.AGENTES_SECRET!)] } as any,
  xavier, org, { name: "Agora", channels: [{ channelId: canal.id, canPost: true }] } as any);
console.log(JSON.stringify({ canal: canal.id, xavier, jeton: token }));
process.exit(0);

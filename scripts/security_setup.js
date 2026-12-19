// mongosh "mongodb://localhost:27017/admin" scripts/security_setup.js
const dbName = "findit";
const d = db.getSiblingDB(dbName);

d.createRole({
  role: "finditApp",
  privileges: [{ resource: { db: dbName, collection: "" },
                 actions: ["find", "insert", "update", "remove", "createIndex"] }],
  roles: []
});
d.createRole({   // analysts only read the privacy-safe views
  role: "finditAnalyst",
  privileges: [
    { resource: { db: dbName, collection: "publicFoundItems" }, actions: ["find"] },
    { resource: { db: dbName, collection: "lostReportStats" }, actions: ["find"] }
  ],
  roles: []
});
d.createUser({ user: "findit_app", pwd: passwordPrompt(), roles: [{ role: "finditApp", db: dbName }] });
d.createUser({ user: "findit_analyst", pwd: passwordPrompt(), roles: [{ role: "finditAnalyst", db: dbName }] });
print("Roles and users created. Enable 'security.authorization: enabled' in mongod.conf.");
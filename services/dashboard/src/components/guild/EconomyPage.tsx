"use client";

import { useState } from "react";
import type { components } from "@fm01/api";
import {
  Button,
  Card,
  DataTable,
  Divider,
  Field,
  InlineNotice,
  MemberChip,
  MultiSelect,
  NumberStepper,
  PageTitle,
  RolePill,
  Section,
  Select,
  Skeleton,
  StatCard,
  TextInput,
  UnsavedChangesBar,
  useAction,
  useDirtyState,
  useUiCopy,
  XIcon,
  type UnsavedCopy,
} from "@/components/ui";
import { useMembers } from "@/components/guild/useMembers";
import type { MemberSummary } from "@/lib/dev-preview";
import { isEqual } from "@/lib/equal";
import { adjustBalanceAction, lookupBalanceAction, saveEconomyShopAction } from "@/lib/guild-actions";
import { formatNumber } from "@/lib/guilds";
import type { Dictionary } from "@/lib/i18n";

type S = components["schemas"];
type Account = { userId: string; balance: S["Balance"] | null; error?: string };

/** The API's `MAX_SHOP_ITEMS`. */
const MAX_SHOP_ITEMS = 9;

type Props = {
  guildId: string;
  title: string;
  copy: Dictionary["pages"]["economy"];
  common: Dictionary["common"];
  unsaved: UnsavedCopy;
  shopFull: string;
  shopTaken: string;
  items: S["ShopItem"][];
  leaderboard: S["LeaderboardEntry"][];
  roles: S["GuildRole"][];
  members: MemberSummary[];
  initialAccount: Account;
};

export default function EconomyPage({ guildId, title, copy, common, unsaved, shopFull, shopTaken, items, leaderboard, roles, members, initialAccount }: Props) {
  const ui = useUiCopy();
  const save = useAction();
  const money = useAction();

  const shop = useDirtyState<S["ShopItemCreate"][]>(
    items.map(({ name, description, price, role_id }) => ({ name, description, price, role_id })),
    (list) => Object.fromEntries(list.map((item) => [item.name.toLowerCase(), item])),
  );

  const [name, setName] = useState("");
  const [price, setPrice] = useState(1000);
  const [description, setDescription] = useState("");
  const [roleId, setRoleId] = useState<string | null>(null);

  const [account, setAccount] = useState<Account | null>(initialAccount);
  const [amount, setAmount] = useState<number | null>(null);
  const [wallet, setWallet] = useState<"cash" | "bank">("cash");

  const roleById = new Map(roles.map((role) => [role.id, role]));
  const roleOptions = roles
    .filter((role) => !role.managed && role.id !== guildId)
    .sort((a, b) => b.position - a.position)
    .map((role) => ({ value: role.id, label: role.name, content: <RolePill role={role} /> }));

  const resolved = useMembers(members);
  const memberById = resolved.byId;
  const chip = (id: string) => <MemberChip id={id} member={memberById.get(id)} />;
  const memberIds = [...new Set([...memberById.keys(), ...leaderboard.map((entry) => entry.user_id)])];
  const memberOptions = memberIds.map((id) => ({ value: id, label: memberById.get(id)?.username ?? id, content: chip(id) }));

  const shopIsFull = shop.draft.length >= MAX_SHOP_ITEMS;
  // Item names are unique ignoring case.
  const nameTaken = shop.draft.some((item) => item.name.toLowerCase() === name.trim().toLowerCase());
  const canAdd = !shopIsFull && !nameTaken && !!name.trim() && !!description.trim() && !!roleId;

  function addItem() {
    if (!roleId) return;
    const item = { name: name.trim(), description: description.trim(), price, role_id: roleId };
    shop.setDraft((draft) => [...draft, item]);
    setName("");
    setPrice(1000);
    setDescription("");
    setRoleId(null);
  }

  function saveShop() {
    const sent = shop.draft;
    // A redefined item is in both lists, so it is deleted and created again.
    const missingFrom = (list: typeof sent) => (item: (typeof sent)[number]) => !list.some((other) => isEqual(item, other));
    save.run(
      () =>
        saveEconomyShopAction(guildId, {
          deleted: shop.saved.filter(missingFrom(sent)).map((item) => item.name),
          created: sent.filter(missingFrom(shop.saved)),
        }),
      () => shop.markSaved(sent, sent),
    );
  }

  async function selectMember(userId: string | null) {
    money.setError(null);
    setAccount(userId ? { userId, balance: null } : null);
    if (!userId) return;
    void resolved.resolve([userId]);
    const result = await lookupBalanceAction(guildId, userId);
    // Another member may have been picked while this one loaded.
    setAccount((current) =>
      current?.userId !== userId ? current : result.ok ? { userId, balance: result.data } : { userId, balance: null, error: result.error },
    );
  }

  function adjust(op: "add" | "remove") {
    if (!account || !amount) return;
    const { userId } = account;
    money.run(
      () => adjustBalanceAction(guildId, op, { user_id: userId, amount, wallet }),
      (balance) => {
        setAccount((current) => (current?.userId === userId ? { userId, balance } : current));
        setAmount(null);
      },
    );
  }

  const balance = account?.balance;
  const loadingBalance = account !== null && balance === null && !account.error;
  const stat = (value: number | undefined) =>
    loadingBalance ? <Skeleton className="mt-1 h-6 w-20" /> : value === undefined ? common.none : formatNumber(value);
  const canAdjust = !money.pending && !!balance && !!amount;
  const moneyError = money.error ?? account?.error;
  const number = (value: number) => <span className="tabular-nums">{formatNumber(value)}</span>;

  return (
    <>
      <PageTitle>{title}</PageTitle>

      <Section id="shop" title={copy.shop} description={copy.shopDescription}>
        <DataTable
          aria-label={copy.shop}
          rows={shop.draft}
          rowKey={(item) => item.name}
          empty={copy.noItems}
          columns={[
            { key: "item", header: copy.item, cell: (item) => item.name },
            { key: "description", header: copy.description, cell: (item) => item.description },
            { key: "price", header: copy.price, cell: (item) => number(item.price) },
            {
              key: "role",
              header: common.role,
              cell: (item) => {
                const role = roleById.get(item.role_id);
                return role ? <RolePill role={role} /> : common.none;
              },
            },
            {
              key: "delete",
              header: <span className="sr-only">{common.delete}</span>,
              className: "w-10 text-right",
              cell: (item) => (
                <button
                  type="button"
                  aria-label={ui.remove.replace("{name}", item.name)}
                  onClick={() => shop.setDraft((draft) => draft.filter((other) => other.name !== item.name))}
                  className="text-text-muted hover:text-text"
                >
                  <XIcon className="size-3.5" />
                </button>
              ),
            },
          ]}
        />
        <Card>
          <h3 className="text-sm font-semibold">{copy.newItem}</h3>
          <div className="grid grid-cols-2 gap-3">
            <Field label={common.name} error={nameTaken ? shopTaken : undefined}>
              <TextInput value={name} onChange={setName} maxLength={100} placeholder={copy.itemPlaceholder} />
            </Field>
            <Field label={copy.price}>
              <NumberStepper value={price} onChange={(value) => value !== null && setPrice(value)} min={0} max={Number.MAX_SAFE_INTEGER} />
            </Field>
          </div>
          <Field label={copy.description}>
            <TextInput value={description} onChange={setDescription} maxLength={500} placeholder={copy.descriptionPlaceholder} />
          </Field>
          <Field label={common.role}>
            <Select options={roleOptions} value={roleId} onChange={setRoleId} placeholder={common.selectRole} clearable searchable />
          </Field>
          {shopIsFull && <p className="text-xs text-text-muted">{shopFull}</p>}
          <Button className="self-start" disabled={!canAdd} onClick={addItem}>
            {copy.addItem}
          </Button>
        </Card>
      </Section>

      <Divider />

      <Section id="balance" title={copy.balance} description={copy.balanceDescription}>
        <Field label={common.member}>
          {/* A multi-select holding one value, because only it accepts a pasted ID. The newest pick wins. */}
          <MultiSelect
            options={memberOptions}
            value={account ? [account.userId] : []}
            onChange={(value) => selectMember(value.at(-1) ?? null)}
            placeholder={account ? undefined : common.selectMember}
            renderChip={chip}
            mobileChipsAbove={false}
            allowCustomInput
          />
        </Field>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <StatCard label={copy.cash} value={stat(balance?.cash)} />
          <StatCard label={copy.bank} value={stat(balance?.bank)} />
          <StatCard label={copy.total} value={stat(balance ? balance.cash + balance.bank : undefined)} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label={copy.amount}>
            <NumberStepper value={amount} onChange={setAmount} min={0} max={Number.MAX_SAFE_INTEGER} nullable placeholder="0" />
          </Field>
          <Field label={copy.wallet}>
            <Select
              options={[
                { value: "cash" as const, label: copy.cash },
                { value: "bank" as const, label: copy.bank },
              ]}
              value={wallet}
              onChange={(value) => value && setWallet(value)}
            />
          </Field>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Button disabled={!canAdjust} onClick={() => adjust("add")}>
            {copy.addMoney}
          </Button>
          <Button variant="outline" disabled={!canAdjust} onClick={() => adjust("remove")}>
            {copy.removeMoney}
          </Button>
        </div>
        {moneyError && <InlineNotice>{moneyError}</InlineNotice>}
      </Section>

      <Divider />

      <Section id="leaderboard" title={copy.leaderboard} description={copy.leaderboardDescription}>
        <DataTable
          aria-label={copy.leaderboard}
          rows={leaderboard.map((entry, index) => ({ ...entry, rank: index + 1 }))}
          rowKey={(entry) => entry.user_id}
          selectedKey={account?.userId}
          onRowClick={(entry) => selectMember(entry.user_id)}
          empty={copy.noMembers}
          columns={[
            { key: "rank", header: "#", className: "w-10", cell: (entry) => entry.rank },
            { key: "member", header: common.member, cell: (entry) => chip(entry.user_id) },
            { key: "cash", header: copy.cash, cell: (entry) => number(entry.cash) },
            { key: "bank", header: copy.bank, cell: (entry) => number(entry.bank) },
            { key: "total", header: copy.total, cell: (entry) => number(entry.cash + entry.bank) },
          ]}
        />
      </Section>

      <UnsavedChangesBar
        dirty={shop.isDirty}
        saving={save.pending}
        error={save.error}
        copy={unsaved}
        onReset={() => {
          shop.reset();
          save.setError(null);
        }}
        onSave={saveShop}
      />
    </>
  );
}

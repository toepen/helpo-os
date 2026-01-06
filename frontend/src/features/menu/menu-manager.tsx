import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Image as ImageIcon, Loader2, Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { ItemDetailsDialog } from "./item-details-dialog";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { MenuImportWizard } from "./menu-import";

type MenuItem = {
  id: number;
  name: string;
  description?: string;
  category?: string;
  price_cents: number;
  image_url?: string;
  is_available: boolean;
  allergens: string[];
  allergens_text?: string;
  dietary_tags: string[];
  chef_notes: string;
  is_alcohol?: boolean;
};

export const MenuManager = () => {
  const queryClient = useQueryClient();
  const [isAdding, setIsAdding] = useState(false);
  const [query, setQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");

  const { data: items, isLoading } = useQuery({
    queryKey: ["menu"],
    queryFn: async () => (await api.get("/api/menu/items")).data as MenuItem[],
  });

  const toggleStock = useMutation({
    mutationFn: async ({ id, status }: { id: number; status: boolean }) => {
      const fd = new FormData();
      fd.append("is_available", String(status));
      await api.patch(`/api/menu/items/${id}/stock`, fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["menu"] }),
  });

  const updateItem = useMutation({
    mutationFn: async (item: MenuItem) => {
      await api.patch(`/api/menu/items/${item.id}`, {
        name: item.name,
        price_cents: item.price_cents,
        category: item.category,
        description: item.description,
        allergens: item.allergens,
        allergens_text: item.allergens_text,
        dietary_tags: item.dietary_tags,
        chef_notes: item.chef_notes,
        is_alcohol: item.is_alcohol,
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["menu"] }),
  });

  const deleteItem = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/api/menu/items/${id}`);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["menu"] }),
  });

  if (isLoading) return <Loader2 className="animate-spin" />;

  const normalizedQuery = query.trim().toLowerCase();
  const categories = Array.from(new Set((items || []).map((item) => item.category || "Allgemein"))).sort();
  const filteredItems =
    items?.filter((item) => {
      if (categoryFilter !== "all" && (item.category || "Allgemein") !== categoryFilter) return false;
      if (!normalizedQuery) return true;
      const haystack = `${item.name} ${item.description || ""} ${item.category || ""}`.toLowerCase();
      return haystack.includes(normalizedQuery);
    }) || [];
  const grouped = filteredItems.reduce<Record<string, MenuItem[]>>((acc, item) => {
    const category = item.category || "Allgemein";
    acc[category] = acc[category] || [];
    acc[category].push(item);
    return acc;
  }, {});

  return (
    <div className="space-y-4">
      <PageToolbar
        title="Speisekarte"
        subtitle="Artikel verwalten, Preise anpassen und Verfügbarkeit steuern."
        actions={
          <Button onClick={() => setIsAdding(!isAdding)} size="sm" variant="primary">
            <Plus className="mr-2 h-4 w-4" /> Neu
          </Button>
        }
      />

      <div className="space-y-4">
        <div className="space-y-3">
          <MenuImportWizard onManualAdd={() => setIsAdding(true)} />
          {isAdding && (
            <AddItemForm
              onClose={() => setIsAdding(false)}
              onCreated={() => queryClient.invalidateQueries({ queryKey: ["menu"] })}
            />
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap gap-3 items-center">
            <Input
              placeholder="Suche nach Name, Kategorie oder Beschreibung"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="min-w-[240px] flex-1"
            />
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">Kategorie</span>
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
              >
                <option value="all">Alle</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="mt-4 space-y-6">
            {Object.keys(grouped).length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm text-slate-500">
                Keine passenden Artikel gefunden.
              </div>
            ) : null}
            {Object.entries(grouped).map(([category, categoryItems]) => (
              <div key={category} className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-700">{category}</h3>
                  <span className="text-xs text-slate-400">{categoryItems.length} Artikel</span>
                </div>
                <div className="space-y-3">
                  {categoryItems.map((item) => (
                    <MenuItemRow
                      key={item.id}
                      item={item}
                      onToggleStock={(id, status) => toggleStock.mutate({ id, status })}
                      onDelete={(id) => deleteItem.mutate(id)}
                      onUpdate={(updated) => updateItem.mutate(updated)}
                      onPatchItem={(updated) => {
                        const newItems = items?.map((it) => (it.id === item.id ? { ...it, ...updated } : it)) || [];
                        queryClient.setQueryData(["menu"], newItems);
                      }}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

const MenuItemRow = ({
  item,
  onToggleStock,
  onDelete,
  onUpdate,
  onPatchItem,
}: {
  item: MenuItem;
  onToggleStock: (id: number, status: boolean) => void;
  onDelete: (id: number) => void;
  onUpdate: (item: MenuItem) => void;
  onPatchItem: (updated: Partial<MenuItem>) => void;
}) => {
  const [name, setName] = useState(item.name);
  const [price, setPrice] = useState((item.price_cents / 100).toFixed(2));
  const [category, setCategory] = useState(item.category || "Allgemein");
  const [description, setDescription] = useState(item.description || "");
  const [details, setDetails] = useState({
    allergens: item.allergens || [],
    allergens_text: item.allergens_text || "",
    dietary_tags: item.dietary_tags || [],
    chef_notes: item.chef_notes || "",
    is_alcohol: item.is_alcohol || false,
  });

  const isDirty =
    name !== item.name ||
    price !== (item.price_cents / 100).toFixed(2) ||
    category !== (item.category || "Allgemein") ||
    description !== (item.description || "") ||
    JSON.stringify(details.allergens) !== JSON.stringify(item.allergens || []) ||
    (details.allergens_text || "") !== (item.allergens_text || "") ||
    JSON.stringify(details.dietary_tags) !== JSON.stringify(item.dietary_tags || []) ||
    details.chef_notes !== (item.chef_notes || "") ||
    details.is_alcohol !== (item.is_alcohol || false);

  const handleReset = () => {
    setName(item.name);
    setPrice((item.price_cents / 100).toFixed(2));
    setCategory(item.category || "Allgemein");
    setDescription(item.description || "");
    setDetails({
      allergens: item.allergens || [],
      allergens_text: item.allergens_text || "",
      dietary_tags: item.dietary_tags || [],
      chef_notes: item.chef_notes || "",
      is_alcohol: item.is_alcohol || false,
    });
  };

  const handleSave = () => {
    const parsed = Number.parseFloat(price.replace(",", "."));
    const priceCents = Number.isFinite(parsed) ? Math.round(parsed * 100) : item.price_cents;
    onUpdate({
      ...item,
      name: name.trim() || item.name,
      category: category.trim() || "Allgemein",
      description: description.trim() || "",
      price_cents: priceCents,
      allergens: details.allergens,
      allergens_text: details.allergens_text,
      dietary_tags: details.dietary_tags,
      chef_notes: details.chef_notes,
      is_alcohol: details.is_alcohol,
    });
  };

  return (
    <details
      className={`group rounded-xl border border-slate-100 bg-slate-50/40 ${
        !item.is_available ? "opacity-70" : ""
      }`}
    >
      <summary className="flex cursor-pointer list-none items-center gap-4 px-4 py-3">
        <div className="w-14 h-14 rounded-lg bg-slate-100 flex items-center justify-center overflow-hidden shrink-0">
          {item.image_url ? (
            <img src={item.image_url} alt={item.name} className="w-full h-full object-cover" />
          ) : (
            <ImageIcon className="text-slate-400" />
          )}
        </div>
        <div className="flex-1">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h4 className="text-sm font-semibold text-slate-800">{item.name}</h4>
              <p className="text-xs text-slate-500 line-clamp-1">{item.description || "—"}</p>
            </div>
            <div className="text-sm font-semibold text-slate-900">
              {(item.price_cents / 100).toFixed(2)}€
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex flex-col items-center">
            <Switch checked={item.is_available} onCheckedChange={(val) => onToggleStock(item.id, val)} />
            <span className="text-[10px] text-slate-400 mt-1">{item.is_available ? "Aktiv" : "Ausverkauft"}</span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="text-slate-500 hover:text-rose-600"
            onClick={(e) => {
              e.preventDefault();
              if (window.confirm("Artikel wirklich löschen?")) {
                onDelete(item.id);
              }
            }}
          >
            <Trash2 className="h-4 w-4" />
          </Button>
          <ChevronDown className="h-4 w-4 text-slate-400 transition-transform group-open:rotate-180" />
        </div>
      </summary>
      <div className="border-t border-slate-100 bg-white px-4 py-4 space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-[2fr_1fr_1fr]">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name" />
          <Input
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            placeholder="Preis (€)"
            type="number"
            step="0.01"
          />
          <Input value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Kategorie" />
        </div>
        <Input
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Beschreibung"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={handleSave} disabled={!isDirty}>
            Speichern
          </Button>
          <Button size="sm" variant="ghost" onClick={handleReset} disabled={!isDirty}>
            Zurücksetzen
          </Button>
          {isDirty ? <span className="text-xs text-slate-400">Änderungen noch nicht gespeichert</span> : null}
        </div>
        <ItemDetailsDialog
          item={details}
          onChange={(updated) => {
            setDetails(updated);
            onPatchItem(updated);
          }}
        />
      </div>
    </details>
  );
};

const AddItemForm = ({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) => {
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [category, setCategory] = useState("Allgemein");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [isSubmitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("name", name);
      fd.append("price_eur", price);
      fd.append("category", category);
      if (description) fd.append("description", description);
      if (file) fd.append("file", file);
      await api.post("/api/menu/items", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      onCreated();
      onClose();
      setName("");
      setPrice("");
      setDescription("");
      setFile(null);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="bg-slate-50 p-4 rounded-2xl shadow-sm space-y-3">
      <div className="flex gap-3">
        <Input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} required />
        <Input
          placeholder="Preis (€)"
          type="number"
          step="0.01"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          required
          className="w-28"
        />
      </div>
      <div className="flex gap-3">
        <Input placeholder="Kategorie" value={category} onChange={(e) => setCategory(e.target.value)} />
        <Input placeholder="Beschreibung (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
      </div>
      <div className="flex items-center gap-3">
        <Input type="file" accept="image/*" onChange={(e) => setFile(e.target.files?.[0] || null)} />
        {file && <span className="text-sm text-slate-600">{file.name}</span>}
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
          Speichern
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          Abbrechen
        </Button>
      </div>
    </form>
  );
};

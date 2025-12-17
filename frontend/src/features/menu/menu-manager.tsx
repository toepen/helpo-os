import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Image as ImageIcon, Loader2, Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { ItemDetailsDialog } from "./item-details-dialog";

type MenuItem = {
  id: number;
  name: string;
  description?: string;
  category?: string;
  price_cents: number;
  image_url?: string;
  is_available: boolean;
  allergens: string[];
  dietary_tags: string[];
  chef_notes: string;
  is_alcohol?: boolean;
};

export const MenuManager = () => {
  const queryClient = useQueryClient();
  const [isAdding, setIsAdding] = useState(false);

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
        dietary_tags: item.dietary_tags,
        chef_notes: item.chef_notes,
        is_alcohol: item.is_alcohol,
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["menu"] }),
  });


  if (isLoading) return <Loader2 className="animate-spin" />;

  return (
    <div className="p-4 max-w-2xl mx-auto pb-24">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-black text-slate-800">Speisekarte</h1>
        <Button onClick={() => setIsAdding(!isAdding)}>
          <Plus className="mr-2 h-4 w-4" /> Neu
        </Button>
      </div>

      {isAdding && <AddItemForm onClose={() => setIsAdding(false)} onCreated={() => queryClient.invalidateQueries({ queryKey: ["menu"] })} />}

      <div className="space-y-4">
        {items?.map((item) => (
          <div
            key={item.id}
            className={`bg-white p-4 rounded-lg border shadow-sm flex gap-4 ${
              !item.is_available ? "opacity-60 bg-slate-50" : ""
            }`}
          >
            <div className="w-16 h-16 bg-slate-100 rounded-md flex items-center justify-center overflow-hidden shrink-0">
              {item.image_url ? (
                <img src={item.image_url} alt={item.name} className="w-full h-full object-cover" />
              ) : (
                <ImageIcon className="text-slate-400" />
              )}
            </div>

            <div className="flex-1">
              <div className="flex justify-between items-start">
                <div>
                  <h3 className="font-bold text-lg">{item.name}</h3>
                  <p className="text-xs uppercase text-slate-500 font-semibold">{item.category || "Allgemein"}</p>
                </div>
                <span className="font-mono font-medium">{(item.price_cents / 100).toFixed(2)}€</span>
              </div>
              <p className="text-slate-500 text-sm line-clamp-1">{item.description}</p>
            </div>

            <div className="flex flex-col items-center justify-center pl-2 border-l">
              <Switch
                checked={item.is_available}
                onCheckedChange={(val) => toggleStock.mutate({ id: item.id, status: val })}
              />
              <span className="text-[10px] uppercase font-bold text-slate-400 mt-1">
                {item.is_available ? "Aktiv" : "Ausverkauft"}
              </span>
              <Button
                variant="ghost"
                size="sm"
                className="mt-2 text-xs"
                onClick={() => {
                  updateItem.mutate(item);
                }}
              >
                Speichern
              </Button>
            </div>
            <div className="w-full mt-2">
              <ItemDetailsDialog
                item={item}
                onChange={(updated) => {
                  const newItems = items?.map((it) => (it.id === item.id ? { ...it, ...updated } : it)) || [];
                  queryClient.setQueryData(["menu"], newItems);
                  updateItem.mutate({ ...item, ...updated });
                }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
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
    <form
      onSubmit={handleSubmit}
      className="bg-blue-50 p-4 rounded-xl mb-6 border border-blue-100 space-y-3"
    >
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

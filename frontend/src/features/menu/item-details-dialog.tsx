import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";

const ALLERGENS = ["Gluten", "Laktose", "Nüsse", "Ei", "Soja"];
const TAGS = ["Vegetarisch", "Vegan", "Halal", "Scharf", "Alkoholfrei"];

type Props = {
  item: {
    allergens: string[];
    allergens_text?: string;
    dietary_tags: string[];
    chef_notes: string;
    is_alcohol?: boolean;
  };
  onChange: (updated: Props["item"]) => void;
};

export const ItemDetailsDialog = ({ item, onChange }: Props) => {
  const [local, setLocal] = useState(item);

  const toggleAllergen = (allergen: string, checked: boolean) => {
    const next = checked
      ? [...local.allergens, allergen]
      : local.allergens.filter((a) => a !== allergen);
    const updated = { ...local, allergens: next };
    setLocal(updated);
    onChange(updated);
  };

  const toggleTag = (tag: string) => {
    const exists = local.dietary_tags.includes(tag);
    const next = exists ? local.dietary_tags.filter((t) => t !== tag) : [...local.dietary_tags, tag];
    const updated = { ...local, dietary_tags: next };
    setLocal(updated);
    onChange(updated);
  };

  return (
    <div className="space-y-6">
      <div>
        <h4 className="font-bold mb-2">Allergene</h4>
        <div className="grid grid-cols-2 gap-2">
          {ALLERGENS.map((allergen) => (
            <label key={allergen} className="flex items-center gap-2 text-sm">
              <Checkbox checked={local.allergens.includes(allergen)} onCheckedChange={(c) => toggleAllergen(allergen, !!c)} />
              {allergen}
            </label>
          ))}
        </div>
        <div className="mt-3">
          <p className="text-xs text-slate-500 mb-2">Freitext für zusätzliche Allergene oder Hinweise.</p>
          <Textarea
            placeholder="z.B. Kann Spuren von Sesam enthalten."
            value={local.allergens_text || ""}
            onChange={(e) => {
              const updated = { ...local, allergens_text: e.target.value };
              setLocal(updated);
              onChange(updated);
            }}
          />
        </div>
      </div>

      <div>
        <h4 className="font-bold mb-2">Eigenschaften</h4>
        <div className="flex flex-wrap gap-2">
          {TAGS.map((tag) => (
            <Badge
              key={tag}
              variant={local.dietary_tags.includes(tag) ? "default" : "outline"}
              onClick={() => toggleTag(tag)}
              className="cursor-pointer"
            >
              {tag}
            </Badge>
          ))}
        </div>
      </div>

      <div>
        <h4 className="font-bold mb-1">Interne Notizen (für die KI)</h4>
        <p className="text-xs text-slate-500 mb-2">Schreibe hier Details, die Kunden fragen könnten.</p>
        <Textarea
          placeholder="z.B. Fleisch vom lokalen Metzger Müller. Sauce hausgemacht."
          value={local.chef_notes}
          onChange={(e) => {
            const updated = { ...local, chef_notes: e.target.value };
            setLocal(updated);
            onChange(updated);
          }}
        />
      </div>

      <div className="flex items-center gap-2">
        <Checkbox
          checked={!!local.is_alcohol}
          onCheckedChange={(c) => {
            const updated = { ...local, is_alcohol: !!c };
            setLocal(updated);
            onChange(updated);
          }}
        />
        <span className="text-sm font-medium">Alkoholhaltig</span>
      </div>
    </div>
  );
};

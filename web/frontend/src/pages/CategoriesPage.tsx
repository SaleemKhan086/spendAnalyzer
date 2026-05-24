import { useEffect, useState } from "react";
import { api } from "../api";
import type { Category } from "../types";

export function CategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);

  useEffect(() => {
    api.categories().then(setCategories).catch(() => setCategories([]));
  }, []);

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-semibold">Categories</h2>
      <p className="text-sm text-slate-500">From config/categories.yaml — edit the file to change budgets.</p>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {categories.map((item) => (
          <div key={item.name} className="card">
            <h3 className="font-medium">{item.name}</h3>
            <p className="mt-2 text-sm text-slate-500">
              {item.budget != null ? `Monthly budget: ₹${item.budget.toLocaleString()}` : "No budget set"}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

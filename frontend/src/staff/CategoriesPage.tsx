import { zodResolver } from '@hookform/resolvers/zod';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil, Plus, Tags, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { toApiError } from '@/api/errors';
import { createCategory, deleteCategory, listCategories, updateCategory } from '@/api/tickets';
import type { Category } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog, Dialog } from '@/components/ui/Dialog';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { TextField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { Switch } from '@/components/ui/Switch';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';
import { formatDate } from '@/lib/format';

import { useStaff } from './context';
import { staffKeys } from './queries';

export default function CategoriesPage() {
  const { slug, isAdmin } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  // null: closed; 'new': create; a category: rename it.
  const [editing, setEditing] = useState<Category | 'new' | null>(null);
  const [deleting, setDeleting] = useState<Category | null>(null);

  const categories = useQuery({
    queryKey: [...staffKeys.categories(slug), 'page', page],
    queryFn: () => listCategories(slug, page),
    placeholderData: keepPreviousData,
  });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: staffKeys.categories(slug) });

  const toggle = useMutation({
    mutationFn: (category: Category) => updateCategory(slug, category.id, { is_active: !category.is_active }),
    onSuccess: (category) => {
      toast.success(`${category.name} is now ${category.is_active ? 'active' : 'inactive'}.`);
      void invalidate();
    },
    onError: (error) => toast.error(toApiError(error).message),
  });
  const remove = useMutation({
    mutationFn: (category: Category) => deleteCategory(slug, category.id),
    onSuccess: (_, category) => {
      setDeleting(null);
      toast.success(`${category.name} was deleted.`);
      void invalidate();
    },
  });

  return (
    <>
      <PageHeader
        title="Categories"
        description={
          isAdmin
            ? 'Customers pick a category when they open a ticket. Inactive categories are hidden from new tickets.'
            : 'Customers pick a category when they open a ticket. Only Company Admins can change categories.'
        }
        actions={
          isAdmin && (
            <Button onClick={() => setEditing('new')}>
              <Plus className="size-4" aria-hidden />
              New category
            </Button>
          )
        }
      />

      {categories.isPending ? (
        <PageLoader />
      ) : categories.isError ? (
        <QueryError error={categories.error} onRetry={() => void categories.refetch()} />
      ) : categories.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState
            icon={Tags}
            title="No categories yet"
            description={isAdmin ? 'Add categories such as Billing or Technical issue to sort incoming tickets.' : undefined}
          />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          <ul className="divide-y divide-slate-100">
            {categories.data.results.map((category) => (
              <li key={category.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">{category.name}</p>
                  <p className="text-xs text-slate-500">Added {formatDate(category.created_at)}</p>
                </div>
                {isAdmin ? (
                  <>
                    <div className="w-40">
                      <Switch
                        label={category.is_active ? 'Active' : 'Inactive'}
                        checked={category.is_active}
                        disabled={toggle.isPending && toggle.variables.id === category.id}
                        onChange={() => toggle.mutate(category)}
                      />
                    </div>
                    <div className="flex gap-1">
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Rename ${category.name}`}
                        onClick={() => setEditing(category)}
                      >
                        <Pencil className="size-4" aria-hidden />
                      </Button>
                      <Button
                        variant="ghostDanger"
                        size="sm"
                        aria-label={`Delete ${category.name}`}
                        onClick={() => {
                          remove.reset();
                          setDeleting(category);
                        }}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </div>
                  </>
                ) : (
                  <Badge tone={category.is_active ? 'green' : 'gray'}>{category.is_active ? 'Active' : 'Inactive'}</Badge>
                )}
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination page={page} count={categories.data.count} noun={['category', 'categories']} onPageChange={setPage} />
          </div>
        </div>
      )}

      {isAdmin && editing && (
        <CategoryDialog
          category={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void invalidate();
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          open
          title={`Delete ${deleting.name}?`}
          description="Categories that tickets use can't be deleted; deactivate them instead."
          confirmLabel="Delete category"
          danger
          pending={remove.isPending}
          error={remove.isError ? toApiError(remove.error).message : null}
          onConfirm={() => remove.mutate(deleting)}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}

const categorySchema = z.object({
  name: z.string().trim().min(1, 'Enter a name.').max(100, 'Use at most 100 characters.'),
});

function CategoryDialog({ category, onClose, onSaved }: { category: Category | null; onClose: () => void; onSaved: () => void }) {
  const { slug } = useStaff();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(categorySchema), defaultValues: { name: category?.name ?? '' } });

  async function submit({ name }: z.infer<typeof categorySchema>) {
    setFormError(null);
    try {
      const saved = category
        ? await updateCategory(slug, category.id, { name })
        : await createCategory(slug, { name, is_active: true });
      toast.success(category ? `Renamed to ${saved.name}.` : `${saved.name} was added.`);
      onSaved();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, ['name']));
    }
  }

  return (
    <Dialog open onClose={onClose} title={category ? 'Rename category' : 'New category'} size="sm">
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField label="Name" autoComplete="off" error={errors.name?.message} {...register('name')} />
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={isSubmitting}>
            {category ? 'Save' : 'Add category'}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

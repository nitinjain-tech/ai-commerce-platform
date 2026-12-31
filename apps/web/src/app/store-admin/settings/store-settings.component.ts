import { CommonModule } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { CatalogService } from '../../core/services/catalog.service';
import { CommerceAdminService } from '../../core/services/commerce-admin.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { StoreStaffMember, TenantSubscription } from '../../core/models/commerce.models';
import { MediaUrlPipe } from '../../shared/pipes/media-url.pipe';
import { SUPPORTED_CURRENCIES } from '../../shared/pipes/store-currency.pipe';

@Component({
  selector: 'app-store-settings',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, MediaUrlPipe],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Store Settings & Team</h1>
        <p class="page-subtitle">
          Manage branding, store currency, and staff access for <strong>{{ storeSlug }}</strong>.
        </p>
      </div>
    </div>

    @if (isLoading()) {
      <div class="card empty-box">Loading store settings...</div>
    } @else {
      <div class="settings-grid">
        <!-- Store Profile & Currency -->
        <section class="card">
          <div class="section-head">
            <div>
              <h2>🏪 Store Profile & Currency</h2>
              <p class="section-sub">Controls storefront identity and currency symbols across Catalog, POS, Orders, and Analytics.</p>
            </div>
          </div>

          @if (profileSuccess()) {
            <div class="alert alert-success">{{ profileSuccess() }}</div>
          }
          @if (profileError()) {
            <div class="alert alert-error">{{ profileError() }}</div>
          }

          <form (ngSubmit)="saveProfile()" class="form-stack">
            <div class="form-group">
              <label for="storeName">Store Name *</label>
              <input
                id="storeName"
                type="text"
                class="form-control"
                [(ngModel)]="name"
                name="name"
                required
                minlength="2"
              />
            </div>

            <div class="form-group">
              <label for="storeCurrency">Store Currency *</label>
              <select
                id="storeCurrency"
                class="form-control"
                [(ngModel)]="currency"
                name="currency"
              >
                @for (c of currencyOptions; track c.code) {
                  <option [value]="c.code">{{ c.label }}</option>
                }
              </select>
              <span class="field-hint">
                Updating currency automatically aligns all catalog products and analytics reporting to {{ currency }}.
              </span>
            </div>

            <div class="form-group">
              <label for="storeDesc">Store Description</label>
              <textarea
                id="storeDesc"
                rows="3"
                class="form-control"
                [(ngModel)]="description"
                name="description"
                placeholder="Tell shoppers what makes your store unique..."
              ></textarea>
            </div>

            <div class="form-group">
              <label for="logoUrl">Store Logo</label>
              <div class="logo-editor-row">
                @if (logoUrl && !logoBroken()) {
                  <img
                    [src]="logoUrl | mediaUrl"
                    alt="Store logo preview"
                    class="logo-preview"
                    (error)="logoBroken.set(true)"
                  />
                } @else {
                  <div class="logo-placeholder">🏪</div>
                }
                <div class="logo-inputs">
                  <input
                    id="logoUrl"
                    type="text"
                    class="form-control"
                    [(ngModel)]="logoUrl"
                    (ngModelChange)="logoBroken.set(false)"
                    name="logoUrl"
                    placeholder="https://... or upload an image"
                  />
                  <label class="btn btn-secondary btn-sm upload-btn">
                    {{ isUploadingLogo() ? 'Uploading...' : '⬆ Upload Logo Image' }}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp,image/gif"
                      hidden
                      [disabled]="isUploadingLogo()"
                      (change)="onLogoFileSelected($event)"
                    />
                  </label>
                </div>
              </div>
            </div>

            <div class="form-actions">
              <button type="submit" class="btn btn-primary" [disabled]="isSavingProfile() || !name.trim()">
                {{ isSavingProfile() ? 'Saving...' : 'Save Store Settings' }}
              </button>
            </div>
          </form>
        </section>

        <!-- Team & Staff Management -->
        <section class="card">
          <div class="section-head">
            <div>
              <h2>👥 Team & Staff Access</h2>
              <p class="section-sub">
                Invite cashiers or managers with <code>store_staff</code> or <code>store_admin</code> access.
              </p>
            </div>
            @if (subscription(); as sub) {
              <span class="quota-pill" [class.limit-hit]="staffLimitReached()">
                {{ staff().length }} / {{ sub.plan.maxStaffUsers }} seats ({{ sub.plan.name }})
              </span>
            }
          </div>

          @if (staffSuccess()) {
            <div class="alert alert-success">{{ staffSuccess() }}</div>
          }
          @if (staffError()) {
            <div class="alert alert-error">
              <span>{{ staffError() }}</span>
              @if (staffError()?.includes('Plan limit')) {
                <a [routerLink]="['/admin', storeSlug, 'billing']" class="upgrade-link">Upgrade Plan →</a>
              }
            </div>
          }

          @if (!isStoreAdmin()) {
            <div class="muted-banner">
              Only users with the <strong>store_admin</strong> role can view or invite team members.
            </div>
          } @else {
            <!-- Invite Form -->
            <form (ngSubmit)="inviteMember()" class="invite-box">
              <h3>+ Invite Team Member</h3>
              <div class="invite-grid">
                <div class="form-group">
                  <label>Full Name *</label>
                  <input
                    type="text"
                    class="form-control"
                    [(ngModel)]="inviteDisplayName"
                    name="inviteDisplayName"
                    placeholder="Riya Sharma"
                    required
                  />
                </div>
                <div class="form-group">
                  <label>Email *</label>
                  <input
                    type="email"
                    class="form-control"
                    [(ngModel)]="inviteEmail"
                    name="inviteEmail"
                    placeholder="riya@yourstore.com"
                    required
                  />
                </div>
                <div class="form-group">
                  <label>Role *</label>
                  <select class="form-control" [(ngModel)]="inviteRole" name="inviteRole">
                    <option value="store_staff">store_staff (Catalog, Inventory & POS)</option>
                    <option value="store_admin">store_admin (Full Admin + Settings)</option>
                  </select>
                </div>
                <div class="form-group">
                  <label>Temporary Password</label>
                  <input
                    type="text"
                    class="form-control"
                    [(ngModel)]="invitePassword"
                    name="invitePassword"
                    placeholder="e.g. StaffPass1 (8+ chars, A-z, 0-9)"
                  />
                </div>
              </div>
              <div class="invite-actions">
                <span class="field-hint">New users need 8+ chars with uppercase, lowercase &amp; a number. Existing emails can leave blank.</span>
                <button
                  type="submit"
                  class="btn btn-primary btn-sm"
                  [disabled]="isInviting() || !inviteDisplayName.trim() || !inviteEmail.trim()"
                >
                  {{ isInviting() ? 'Inviting...' : 'Add to Team' }}
                </button>
              </div>
            </form>

            <!-- Staff List -->
            @if (staff().length === 0) {
              <div class="empty-inline">No team members found.</div>
            } @else {
              <div class="staff-table-wrap">
                <table class="staff-table">
                  <thead>
                    <tr>
                      <th>Member</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th style="text-align: right;">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (m of staff(); track m.userId) {
                      <tr>
                        <td>
                          <div class="member-name">
                            {{ m.displayName }}
                            @if (m.userId === authService.currentUser()?.id) {
                              <span class="you-pill">You</span>
                            }
                          </div>
                          <div class="member-email">{{ m.email }}</div>
                        </td>
                        <td>
                          <select
                            class="role-select"
                            [ngModel]="m.role"
                            [ngModelOptions]="{ standalone: true }"
                            (ngModelChange)="changeMemberRole(m, $event)"
                          >
                            <option value="store_staff">store_staff</option>
                            <option value="store_admin">store_admin</option>
                          </select>
                        </td>
                        <td>
                          <span class="status-pill" [class.active]="m.isActive">
                            {{ m.isActive ? 'Active' : 'Inactive' }}
                          </span>
                        </td>
                        <td style="text-align: right;">
                          <button
                            type="button"
                            class="btn btn-secondary btn-xs"
                            [disabled]="m.userId === authService.currentUser()?.id"
                            (click)="removeMember(m)"
                          >
                            Remove
                          </button>
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            }
          }
        </section>
      </div>
    }
  `,
  styles: [`
    .page-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 1rem;
      margin-bottom: 1.5rem;
    }
    .page-title { margin: 0; font-size: 1.5rem; color: #0f172a; }
    .page-subtitle { margin: 0.25rem 0 0; color: #64748b; font-size: 0.875rem; }
    .settings-grid {
      display: grid;
      grid-template-columns: 1fr 1.15fr;
      gap: 1.5rem;
      align-items: start;
    }
    @media (max-width: 960px) {
      .settings-grid { grid-template-columns: 1fr; }
    }
    .section-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-bottom: 1.25rem;
    }
    .section-head h2 { margin: 0; font-size: 1.125rem; color: #0f172a; }
    .section-sub { margin: 0.25rem 0 0; font-size: 0.8125rem; color: #64748b; }
    .form-stack { display: flex; flex-direction: column; gap: 1rem; }
    .form-group { display: flex; flex-direction: column; gap: 0.35rem; margin-bottom: 0; }
    .form-group label { font-size: 0.8125rem; font-weight: 600; color: #334155; }
    .field-hint { font-size: 0.75rem; color: #64748b; }
    .logo-editor-row {
      display: flex;
      align-items: flex-start;
      gap: 0.875rem;
      flex-wrap: wrap;
    }
    .logo-preview, .logo-placeholder {
      width: 64px;
      height: 64px;
      border-radius: 0.625rem;
      border: 1px solid #e2e8f0;
      object-fit: cover;
      background: #f8fafc;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 1.5rem;
      flex-shrink: 0;
    }
    .logo-inputs {
      flex: 1;
      min-width: 200px;
      display: flex;
      flex-direction: column;
      gap: 0.5rem;
    }
    .upload-btn { width: fit-content; cursor: pointer; }
    .form-actions { display: flex; justify-content: flex-end; margin-top: 0.25rem; }
    .quota-pill {
      background: #eff6ff;
      color: #1d4ed8;
      font-size: 0.75rem;
      font-weight: 700;
      padding: 0.25rem 0.6rem;
      border-radius: 9999px;
      white-space: nowrap;
    }
    .quota-pill.limit-hit { background: #fef3c7; color: #92400e; }
    .alert {
      padding: 0.75rem 1rem;
      border-radius: 0.5rem;
      font-size: 0.84rem;
      margin-bottom: 1rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
    }
    .alert-success { background: #dcfce7; color: #166534; }
    .alert-error { background: #fef2f2; color: #b91c1c; }
    .upgrade-link { font-weight: 700; color: #1d4ed8; }
    .muted-banner {
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.5rem;
      padding: 1rem;
      color: #475569;
      font-size: 0.875rem;
    }
    .invite-box {
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 0.625rem;
      padding: 1rem;
      margin-bottom: 1.25rem;
    }
    .invite-box h3 { margin: 0 0 0.75rem; font-size: 0.95rem; color: #0f172a; }
    .invite-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0.75rem;
    }
    @media (max-width: 640px) {
      .invite-grid { grid-template-columns: 1fr; }
    }
    .invite-actions {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-top: 0.875rem;
    }
    .staff-table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .staff-table { width: 100%; min-width: 480px; border-collapse: collapse; }
    .staff-table th, .staff-table td {
      padding: 0.75rem 0.65rem;
      border-bottom: 1px solid #f1f5f9;
      text-align: left;
      font-size: 0.84rem;
    }
    .staff-table th {
      font-size: 0.72rem;
      text-transform: uppercase;
      color: #64748b;
      background: #f8fafc;
    }
    .member-name { font-weight: 600; color: #0f172a; display: flex; align-items: center; gap: 0.4rem; }
    .member-email { font-size: 0.75rem; color: #64748b; }
    .you-pill {
      background: #e2e8f0;
      color: #334155;
      font-size: 0.65rem;
      padding: 0.1rem 0.4rem;
      border-radius: 9999px;
      font-weight: 700;
    }
    .role-select {
      padding: 0.3rem 0.5rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.375rem;
      font-size: 0.8rem;
      background: #fff;
    }
    .status-pill {
      padding: 0.15rem 0.5rem;
      border-radius: 9999px;
      font-size: 0.7rem;
      font-weight: 700;
      background: #f1f5f9;
      color: #64748b;
    }
    .status-pill.active { background: #dcfce7; color: #166534; }
    .btn-sm { padding: 0.4rem 0.85rem; font-size: 0.8125rem; }
    .btn-xs { padding: 0.25rem 0.55rem; font-size: 0.75rem; }
    .empty-box, .empty-inline { padding: 2rem; text-align: center; color: #64748b; }
  `],
})
export class StoreAdminSettingsComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly commerceService = inject(CommerceAdminService);
  private readonly catalogService = inject(CatalogService);
  readonly authService = inject(AuthService);
  readonly tenantContext = inject(TenantContextService);

  readonly currencyOptions = SUPPORTED_CURRENCIES;

  storeSlug = '';
  name = '';
  description = '';
  currency = 'INR';
  logoUrl = '';

  inviteDisplayName = '';
  inviteEmail = '';
  invitePassword = '';
  inviteRole: 'store_staff' | 'store_admin' = 'store_staff';

  readonly isLoading = signal(true);
  readonly isSavingProfile = signal(false);
  readonly isUploadingLogo = signal(false);
  readonly logoBroken = signal(false);
  readonly profileSuccess = signal<string | null>(null);
  readonly profileError = signal<string | null>(null);

  readonly staff = signal<StoreStaffMember[]>([]);
  readonly subscription = signal<TenantSubscription | null>(null);
  readonly isInviting = signal(false);
  readonly staffSuccess = signal<string | null>(null);
  readonly staffError = signal<string | null>(null);

  readonly isStoreAdmin = computed(() => {
    const user = this.authService.currentUser();
    if (!user) return false;
    if (user.isPlatformAdmin) return true;
    return user.memberships.some(
      (m) => m.storeSlug === this.storeSlug && m.role === 'store_admin'
    );
  });

  readonly staffLimitReached = computed(() => {
    const sub = this.subscription();
    if (!sub) return false;
    const activeCount = this.staff().filter((m) => m.isActive).length;
    return activeCount >= sub.plan.maxStaffUsers;
  });

  ngOnInit(): void {
    this.storeSlug = this.route.parent?.snapshot.paramMap.get('storeSlug') || '';
    if (!this.storeSlug) {
      this.isLoading.set(false);
      return;
    }
    this.loadAll();
  }

  loadAll(): void {
    this.isLoading.set(true);
    this.commerceService.getStoreSettings(this.storeSlug).subscribe({
      next: (tenant) => {
        this.name = tenant.name;
        this.description = tenant.description || '';
        this.currency = (tenant.currency || 'INR').toUpperCase();
        this.logoUrl = tenant.logoUrl || tenant.logo_url || '';
        this.tenantContext.setTenant(tenant);
        this.isLoading.set(false);
      },
      error: () => this.isLoading.set(false),
    });

    this.commerceService.getStoreSubscription(this.storeSlug).subscribe({
      next: (sub) => this.subscription.set(sub),
    });

    if (this.isStoreAdmin()) {
      this.loadStaff();
    }
  }

  loadStaff(): void {
    this.commerceService.listStoreStaff(this.storeSlug).subscribe({
      next: (members) => this.staff.set(members),
    });
  }

  onLogoFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;

    this.isUploadingLogo.set(true);
    this.profileError.set(null);
    this.catalogService.adminUploadMedia(this.storeSlug, file).subscribe({
      next: (res) => {
        this.logoUrl = res.url;
        this.logoBroken.set(false);
        this.isUploadingLogo.set(false);
      },
      error: (err) => {
        this.isUploadingLogo.set(false);
        this.profileError.set(err?.error?.detail || 'Failed to upload logo.');
      },
    });
  }

  saveProfile(): void {
    if (!this.name.trim()) return;
    this.isSavingProfile.set(true);
    this.profileSuccess.set(null);
    this.profileError.set(null);

    this.commerceService
      .updateStoreSettings(this.storeSlug, {
        name: this.name.trim(),
        description: this.description.trim() || null,
        currency: this.currency,
        logoUrl: this.logoUrl.trim() || null,
      })
      .subscribe({
        next: (updated) => {
          this.isSavingProfile.set(false);
          this.tenantContext.setTenant(updated);
          this.profileSuccess.set(
            `✓ Store profile & currency (${updated.currency}) updated across your store.`
          );
        },
        error: (err) => {
          this.isSavingProfile.set(false);
          this.profileError.set(this.formatApiError(err, 'Failed to save store settings.'));
        },
      });
  }

  inviteMember(): void {
    if (!this.inviteDisplayName.trim() || !this.inviteEmail.trim()) return;
    this.isInviting.set(true);
    this.staffSuccess.set(null);
    this.staffError.set(null);

    this.commerceService
      .inviteStoreStaff(this.storeSlug, {
        displayName: this.inviteDisplayName.trim(),
        email: this.inviteEmail.trim(),
        password: this.invitePassword.trim() || undefined,
        role: this.inviteRole,
      })
      .subscribe({
        next: (member) => {
          this.isInviting.set(false);
          this.inviteDisplayName = '';
          this.inviteEmail = '';
          this.invitePassword = '';
          this.staffSuccess.set(
            `✓ Added ${member.displayName} (${member.email}) as ${member.role}.`
          );
          this.loadStaff();
        },
        error: (err) => {
          this.isInviting.set(false);
          this.staffError.set(this.formatApiError(err, 'Failed to invite team member.'));
        },
      });
  }

  private formatApiError(err: any, fallback: string): string {
    const errors = err?.error?.errors;
    if (Array.isArray(errors) && errors.length > 0) {
      const labels: Record<string, string> = {
        email: 'Email',
        password: 'Password',
        displayName: 'Full Name',
        display_name: 'Full Name',
        name: 'Store Name',
        currency: 'Currency',
        logoUrl: 'Logo URL',
        logo_url: 'Logo URL',
      };
      const messages = errors.map((e: any) => {
        const loc = Array.isArray(e?.loc) ? e.loc[e.loc.length - 1] : '';
        const field = labels[loc] || (loc ? String(loc) : 'Field');
        let msg = String(e?.msg || 'is invalid').replace(/^Value error,\s*/i, '');
        if (loc === 'email' && msg.toLowerCase().includes('pattern')) {
          msg = 'Please enter a valid email address (e.g. riya@store.com).';
        } else if (loc === 'password' && msg.toLowerCase().includes('at least 8')) {
          msg = 'Must be at least 8 characters with uppercase, lowercase, and a number.';
        }
        return `${field}: ${msg}`;
      });
      return messages.join(' · ');
    }
    return err?.error?.detail || fallback;
  }

  changeMemberRole(member: StoreStaffMember, role: 'store_staff' | 'store_admin'): void {
    if (role === member.role) return;
    this.staffSuccess.set(null);
    this.staffError.set(null);
    this.commerceService
      .updateStoreStaff(this.storeSlug, member.userId, { role })
      .subscribe({
        next: (updated) => {
          this.staffSuccess.set(`✓ Updated ${updated.displayName}'s role to ${updated.role}.`);
          this.loadStaff();
        },
        error: (err) => {
          this.staffError.set(err?.error?.detail || 'Failed to update role.');
          this.loadStaff();
        },
      });
  }

  removeMember(member: StoreStaffMember): void {
    if (!confirm(`Remove ${member.displayName} (${member.email}) from ${this.storeSlug}?`)) return;
    this.staffSuccess.set(null);
    this.staffError.set(null);
    this.commerceService.removeStoreStaff(this.storeSlug, member.userId).subscribe({
      next: () => {
        this.staffSuccess.set(`✓ Removed ${member.displayName} from team.`);
        this.loadStaff();
      },
      error: (err) => {
        this.staffError.set(err?.error?.detail || 'Failed to remove team member.');
      },
    });
  }
}

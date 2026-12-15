import { Component, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { LoadingSpinnerComponent } from '../../shared/components/loading-spinner/loading-spinner.component';

@Component({
  selector: 'app-register',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterLink, LoadingSpinnerComponent],
  template: `
    <div class="auth-wrapper">
      <div class="auth-shell">
        <!-- Animated Brand Motion Showcase -->
        <aside class="auth-visual">
          <img src="/images/auth-brand-visual.jpg" alt="" class="visual-motion-bg" />
          <div class="visual-overlay"></div>
          <div class="visual-orb" aria-hidden="true"></div>

          <div class="visual-content">
            @if (tenantContext.currentTenant(); as tenant) {
              <span class="brand-tagline-pill">Welcome to {{ tenant.name }}</span>
              <h2 class="visual-heading">Create your shopper account in seconds.</h2>
              <p class="visual-copy">
                Save your shipping details, track every order effortlessly, and enjoy a faster checkout.
              </p>
            } @else {
              <span class="brand-tagline-pill">✨ Smart Storefronts · Sharper Profits</span>
              <h2 class="visual-heading">Shop effortlessly. Grow profitably.</h2>
              <p class="visual-copy">
                Create your account to enjoy one-click ordering, real-time order updates, and personalized store experiences.
              </p>
            }

            <div class="visual-badges">
              <div class="float-badge badge-a">
                <span class="b-dot green"></span>
                <span>Instant Order Updates</span>
              </div>
              <div class="float-badge badge-b">
                <span class="b-dot blue"></span>
                <span>Trusted Store Privacy</span>
              </div>
            </div>
          </div>
        </aside>

        <!-- Registration Form Panel -->
        <div class="auth-form-panel">
          <div class="store-context-tag">
            {{ tenantContext.currentTenant()?.name || 'Velora Commerce' }}
          </div>
          <h1 class="title">Create Account</h1>
          <p class="subtitle">Join {{ tenantContext.currentTenant()?.name || 'Velora Commerce' }} in less than a minute</p>

          @if (errorMessage) {
            <div class="alert alert-danger">{{ errorMessage }}</div>
          }

          @if (successMessage) {
            <div class="alert alert-success">{{ successMessage }}</div>
          }

          <form [formGroup]="registerForm" (ngSubmit)="onSubmit()">
            <div class="form-group">
              <label class="form-label" for="displayName">Full Name</label>
              <input
                id="displayName"
                type="text"
                class="form-control"
                formControlName="displayName"
                placeholder="Jane Doe"
                autocomplete="name"
              />
              @if (registerForm.get('displayName')?.touched && registerForm.get('displayName')?.invalid) {
                <small class="error-msg">Please enter your name (at least 2 characters).</small>
              }
            </div>

            <div class="form-group">
              <label class="form-label" for="email">Email address</label>
              <input
                id="email"
                type="email"
                class="form-control"
                formControlName="email"
                placeholder="you&#64;example.com"
                autocomplete="email"
              />
              @if (registerForm.get('email')?.touched && registerForm.get('email')?.invalid) {
                <small class="error-msg">Please enter a valid email address.</small>
              }
            </div>

            <div class="form-group">
              <label class="form-label" for="password">Password</label>
              <div class="password-field">
                <input
                  id="password"
                  [type]="showPassword() ? 'text' : 'password'"
                  class="form-control pwd-input"
                  formControlName="password"
                  placeholder="Create a strong password"
                  autocomplete="new-password"
                />
                <button
                  type="button"
                  class="pwd-toggle"
                  (click)="showPassword.set(!showPassword())"
                  [attr.aria-label]="showPassword() ? 'Hide password' : 'Show password'"
                >
                  {{ showPassword() ? 'Hide' : 'Show' }}
                </button>
              </div>
              <small class="field-hint">
                At least 8 characters with uppercase, lowercase, and a number.
              </small>
            </div>

            <button
              type="submit"
              class="btn btn-primary submit-btn"
              [disabled]="registerForm.invalid || isLoading"
            >
              @if (isLoading) {
                <app-loading-spinner [size]="16" [inline]="true" message="Creating account..."></app-loading-spinner>
              } @else {
                Create Free Account
              }
            </button>
          </form>

          <div class="footer-links">
            <span>Already have an account? </span>
            <a routerLink="/login">Sign in →</a>
          </div>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .auth-wrapper {
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 70vh;
      padding: 1rem 0;
    }
    .auth-shell {
      display: grid;
      grid-template-columns: 1.05fr 1fr;
      width: 100%;
      max-width: 920px;
      background: #ffffff;
      border-radius: 1.25rem;
      overflow: hidden;
      border: 1px solid #e2e8f0;
      box-shadow: 0 24px 50px -12px rgba(15, 23, 42, 0.16);
      animation: panelEnter 0.45s ease-out;
    }
    .auth-visual {
      position: relative;
      background: #0b1120;
      color: #ffffff;
      padding: 2.25rem;
      display: flex;
      flex-direction: column;
      justify-content: flex-end;
      overflow: hidden;
      min-height: 510px;
    }
    .visual-motion-bg {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      animation: slowKenBurns 18s ease-in-out infinite alternate;
      will-change: transform;
    }
    .visual-overlay {
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(11, 17, 32, 0.28) 0%, rgba(11, 17, 32, 0.88) 72%, rgba(11, 17, 32, 0.96) 100%);
    }
    .visual-orb {
      position: absolute;
      width: 220px;
      height: 220px;
      top: -60px;
      right: -40px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(16, 185, 129, 0.4), transparent 70%);
      filter: blur(30px);
      animation: orbDrift 9s ease-in-out infinite alternate;
    }
    .visual-content {
      position: relative;
      z-index: 2;
    }
    .brand-tagline-pill {
      display: inline-block;
      padding: 0.28rem 0.75rem;
      border-radius: 9999px;
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      background: rgba(16, 185, 129, 0.22);
      border: 1px solid rgba(52, 211, 153, 0.35);
      color: #6ee7b7;
      margin-bottom: 0.85rem;
    }
    .visual-heading {
      font-size: 1.65rem;
      font-weight: 800;
      line-height: 1.2;
      margin-bottom: 0.65rem;
      color: #ffffff;
    }
    .visual-copy {
      font-size: 0.875rem;
      color: #cbd5e1;
      line-height: 1.55;
      margin-bottom: 1.25rem;
    }
    .visual-badges {
      display: flex;
      flex-wrap: wrap;
      gap: 0.6rem;
    }
    .float-badge {
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      padding: 0.45rem 0.75rem;
      border-radius: 0.65rem;
      background: rgba(15, 23, 42, 0.72);
      border: 1px solid rgba(255, 255, 255, 0.16);
      backdrop-filter: blur(8px);
      font-size: 0.75rem;
      font-weight: 600;
      color: #f8fafc;
    }
    .badge-a { animation: badgeBob 5s ease-in-out infinite; }
    .badge-b { animation: badgeBob 6s ease-in-out infinite reverse; }
    .b-dot { width: 8px; height: 8px; border-radius: 50%; }
    .b-dot.green { background: #10b981; box-shadow: 0 0 8px #10b981; }
    .b-dot.blue { background: #38bdf8; box-shadow: 0 0 8px #38bdf8; }

    .auth-form-panel {
      padding: 2.35rem 2.25rem;
      display: flex;
      flex-direction: column;
      justify-content: center;
    }
    .store-context-tag {
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #2563eb;
      margin-bottom: 0.35rem;
    }
    .title {
      font-size: 1.6rem;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: #0f172a;
      margin-bottom: 0.25rem;
    }
    .subtitle {
      font-size: 0.875rem;
      color: #64748b;
      margin-bottom: 1.4rem;
    }
    .alert {
      padding: 0.75rem 1rem;
      border-radius: var(--radius-sm);
      font-size: 0.875rem;
      margin-bottom: 1.1rem;
    }
    .alert-danger {
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: var(--danger);
    }
    .alert-success {
      background: #f0fdf4;
      border: 1px solid #bbf7d0;
      color: var(--success);
    }
    .password-field {
      position: relative;
      display: flex;
      align-items: center;
    }
    .pwd-input {
      padding-right: 4rem;
    }
    .pwd-toggle {
      position: absolute;
      right: 0.65rem;
      background: none;
      border: none;
      font-size: 0.75rem;
      font-weight: 600;
      color: #64748b;
      padding: 0.25rem 0.4rem;
    }
    .pwd-toggle:hover {
      color: #0f172a;
    }
    .field-hint {
      display: block;
      margin-top: 0.35rem;
      font-size: 0.75rem;
      color: #64748b;
    }
    .error-msg {
      color: var(--danger);
      font-size: 0.75rem;
      margin-top: 0.25rem;
      display: block;
    }
    .submit-btn {
      width: 100%;
      margin-top: 0.5rem;
      padding: 0.78rem;
      font-weight: 600;
      border-radius: 0.5rem;
    }
    .footer-links {
      text-align: center;
      margin-top: 1.4rem;
      font-size: 0.875rem;
      color: #64748b;
    }
    @keyframes slowKenBurns {
      0% { transform: scale(1) translate3d(0, 0, 0); }
      100% { transform: scale(1.1) translate3d(-2%, -2%, 0); }
    }
    @keyframes orbDrift {
      0% { transform: translate(0, 0); }
      100% { transform: translate(-22px, 18px); }
    }
    @keyframes badgeBob {
      0%, 100% { transform: translateY(0); }
      50% { transform: translateY(-4px); }
    }
    @keyframes panelEnter {
      from { opacity: 0; transform: translateY(8px); }
      to { opacity: 1; transform: translateY(0); }
    }
    @media (max-width: 820px) {
      .auth-shell {
        grid-template-columns: 1fr;
        max-width: 460px;
      }
      .auth-visual {
        min-height: 175px;
        padding: 1.35rem;
      }
      .visual-copy, .visual-badges {
        display: none;
      }
      .visual-heading {
        font-size: 1.25rem;
        margin-bottom: 0;
      }
      .auth-form-panel {
        padding: 1.75rem 1.35rem;
      }
    }
    @media (prefers-reduced-motion: reduce) {
      .visual-motion-bg, .visual-orb, .badge-a, .badge-b, .auth-shell {
        animation: none !important;
      }
    }
  `]
})
export class RegisterComponent {
  private readonly fb = inject(FormBuilder);
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);
  readonly tenantContext = inject(TenantContextService);

  isLoading = false;
  errorMessage = '';
  successMessage = '';
  readonly showPassword = signal(false);

  registerForm: FormGroup = this.fb.group({
    displayName: ['', [Validators.required, Validators.minLength(2)]],
    email: ['', [Validators.required, Validators.email]],
    password: [
      '',
      [
        Validators.required,
        Validators.minLength(8),
        Validators.pattern(/^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,128}$/),
      ],
    ],
  });

  onSubmit(): void {
    if (this.registerForm.invalid) return;

    this.isLoading = true;
    this.errorMessage = '';
    this.successMessage = '';

    const payload = {
      ...this.registerForm.value,
      store_slug: this.tenantContext.currentTenant()?.slug || undefined,
    };

    this.authService.register(payload).subscribe({
      next: () => {
        this.isLoading = false;
        this.successMessage = 'Account created successfully! Redirecting to sign in...';
        setTimeout(() => this.router.navigate(['/login']), 1500);
      },
      error: (err) => {
        this.isLoading = false;
        this.errorMessage = err?.error?.detail || 'Registration failed. Please try again.';
      }
    });
  }
}

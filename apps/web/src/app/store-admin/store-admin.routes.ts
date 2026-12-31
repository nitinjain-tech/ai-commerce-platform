import { Routes } from '@angular/router';
import { StoreAdminLayoutComponent } from './layout/store-admin-layout.component';
import { StoreAdminDashboardComponent } from './dashboard/store-admin-dashboard.component';
import { StoreAdminProductListComponent } from './products/product-list.component';
import { StoreAdminProductFormComponent } from './products/product-form.component';
import { StoreAdminCategoryListComponent } from './categories/category-list.component';
import { StoreAdminInventoryListComponent } from './inventory/inventory-list.component';
import { StoreAdminOrderListComponent } from './orders/order-list.component';
import { StoreAdminCustomerListComponent } from './customers/customer-list.component';
import { StoreAdminBillingComponent } from './billing/billing.component';
import { StoreAdminAnalyticsDashboardComponent } from './analytics/analytics-dashboard.component';
import { StoreAdminSettingsComponent } from './settings/store-settings.component';
import { StoreAdminDropshippingHubComponent } from './dropshipping/dropshipping-hub.component';
import { StoreAdminAICopilotComponent } from './ai-copilot/ai-copilot.component';
import { authGuard } from '../core/guards/auth.guard';
import { roleGuard } from '../core/guards/role.guard';

export const STORE_ADMIN_ROUTES: Routes = [
  {
    path: '',
    component: StoreAdminLayoutComponent,
    canActivate: [authGuard, roleGuard('store_admin', 'store_staff')],
    children: [
      {
        path: '',
        component: StoreAdminDashboardComponent,
      },
      {
        path: 'analytics',
        component: StoreAdminAnalyticsDashboardComponent,
      },
      {
        path: 'ai',
        component: StoreAdminAICopilotComponent,
      },
      {
        path: 'products',
        component: StoreAdminProductListComponent,
      },
      {
        path: 'products/new',
        component: StoreAdminProductFormComponent,
      },
      {
        path: 'products/:id/edit',
        component: StoreAdminProductFormComponent,
      },
      {
        path: 'categories',
        component: StoreAdminCategoryListComponent,
      },
      {
        path: 'inventory',
        component: StoreAdminInventoryListComponent,
      },
      {
        path: 'orders',
        component: StoreAdminOrderListComponent,
      },
      {
        path: 'customers',
        component: StoreAdminCustomerListComponent,
      },
      {
        path: 'dropshipping',
        component: StoreAdminDropshippingHubComponent,
      },
      {
        path: 'billing',
        component: StoreAdminBillingComponent,
      },
      {
        path: 'settings',
        component: StoreAdminSettingsComponent,
        canActivate: [roleGuard('store_admin')],
      },
    ],
  },
];

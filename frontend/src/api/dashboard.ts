import { api } from './client';
import type { DashboardSummary } from './types';

export function getDashboard(): Promise<DashboardSummary> {
  return api.get<DashboardSummary>('/v1/dashboard');
}

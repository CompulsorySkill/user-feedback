export const AUDIT_ACTIONS: Array<{ value: string; label: string }> = [
  { value: 'board.create', label: '创建看板' },
  { value: 'board.update', label: '修改看板' },
  { value: 'board.delete', label: '删除看板' },
  { value: 'tag.create', label: '新增标签' },
  { value: 'tag.delete', label: '删除标签' },
  { value: 'post.update', label: '编辑反馈' },
  { value: 'post.category', label: '变更反馈分类' },
  { value: 'post.close', label: '作者关闭反馈' },
  { value: 'post.reopen', label: '重新打开反馈' },
  { value: 'requirement.create', label: '新建需求项' },
  { value: 'requirement.update', label: '编辑需求项' },
  { value: 'requirement.delete', label: '删除需求项' },
  { value: 'requirement.status', label: '变更需求项状态' },
  { value: 'requirement.assignees', label: '调整需求项指派' },
  { value: 'requirement.claim', label: '认领需求项' },
  { value: 'requirement.unclaim', label: '退出需求项' },
  { value: 'requirement.posts', label: '调整需求项关联反馈' },
  { value: 'changelog.create', label: '创建更新日志' },
  { value: 'changelog.update', label: '编辑更新日志' },
  { value: 'changelog.delete', label: '删除更新日志' },
  { value: 'changelog.publish', label: '发布更新日志' },
  { value: 'changelog.unpublish', label: '撤回更新日志' },
  { value: 'announcement.create', label: '创建公告' },
  { value: 'announcement.update', label: '编辑公告' },
  { value: 'announcement.delete', label: '删除公告' },
  { value: 'announcement.publish', label: '发布公告' },
  { value: 'announcement.unpublish', label: '撤回公告' },
  { value: 'announcement.pin', label: '置顶公告' },
  { value: 'announcement.unpin', label: '取消置顶公告' },
  { value: 'upload.cleanup', label: '清理上传对象' },
  { value: 'user.role_change', label: '调整用户角色' },
];

const ACTION_LABELS = new Map(AUDIT_ACTIONS.map((item) => [item.value, item.label]));

export function auditActionLabel(action: string): string {
  return ACTION_LABELS.get(action) ?? action;
}

export function formatAuditDetail(detail: Record<string, unknown> | null): string {
  if (!detail) return '';
  return Object.entries(detail)
    .map(([key, value]) => `${key}: ${typeof value === 'string' ? value : JSON.stringify(value)}`)
    .join(' · ');
}

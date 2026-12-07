-- Publish reviewed images locally, and keep relative research links working.
local repo = 'https://github.com/PipeKnight/family-tree/blob/main/'
local map_path = '../media/maps/bazarnaya-kensha-mikhailovskie-vyselki.png'
local map_name = 'bazarnaya-kensha-mikhailovskie-vyselki.png'
local charts = {
  ['penza-kensha-data/population.png'] = 'population.png',
  ['penza-kensha-data/1911-ethnography.png'] = '1911-ethnography.png',
  ['penza-kensha-data/1917-surnames.png'] = '1917-surnames.png',
  ['penza-kensha-data/revision-households.png'] = 'revision-households.png',
  ['penza-surnames/kensha-1897-1900.png'] = 'kensha-1897-1900.png',
  ['penza-surnames/kensha-1917.png'] = 'kensha-1917.png',
  ['penza-surnames/chernozerye-1917.png'] = 'chernozerye-1917.png',
}
function Link(link)
  local target = link.target
  if target == 'https://pipeknight.github.io/family-tree/kensha/' then
    -- Give readers of the GitHub source a link to Pages; omit the self-link on Pages.
    return {}
  end
  local index_url = 'https://pipeknight.github.io/family-tree/kensha/familii-1917/'
  if target == index_url or target:sub(1, #index_url + 1) == index_url .. '#' then
    link.target = 'familii-1917/' .. target:sub(#index_url + 1)
    return link
  end
  if target == 'https://pipeknight.github.io/family-tree/chernozerye/familii-1917/' then
    link.target = '../chernozerye/familii-1917/'
    return link
  end
  if target == map_path then
    link.target = 'assets/' .. map_name
    return link
  end
  if target:match('^https?://') or target:match('^#') then
    return link
  end
  if target:match('^/') or target:find(':', 1, true) or target:find('\\', 1, true) then
    return link.content
  end
  local path, tail = target:match('^([^?#]*)(.*)$')
  local parts = {'research'}
  for part in path:gmatch('[^/]+') do
    if part == '..' then
      if #parts == 0 then return link.content end
      table.remove(parts)
    elseif part ~= '.' then
      table.insert(parts, part)
    end
  end
  link.target = repo .. table.concat(parts, '/') .. tail
  return link
end
function Image(image)
  local name = charts[image.src]
  if image.src == map_path then
    name = map_name
    image.attributes.width = '844'
    image.attributes.height = '552'
  elseif not name then
    error('Kensha article image must be a reviewed local asset: ' .. image.src)
  end
  image.src = 'assets/' .. name
  image.attributes.loading = 'lazy'
  return image
end

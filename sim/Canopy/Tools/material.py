import unreal as u
lib=u.MaterialEditingLibrary
for name,leaf in [('Forest',False),('Foliage',True)]:
    mat=u.AssetToolsHelpers.get_asset_tools().create_asset(name,'/Game',u.Material,u.MaterialFactoryNew())
    mat.set_editor_property('two_sided',True)
    if leaf: mat.set_editor_property('blend_mode',u.BlendMode.BLEND_MASKED)
    tex=lib.create_material_expression(mat,u.MaterialExpressionTextureSampleParameter2D,-440,-50)
    tex.set_editor_property('parameter_name','Albedo')
    tex.set_editor_property('texture',u.load_asset('/Engine/EngineResources/DefaultTexture'))
    lib.connect_material_property(tex,'RGB',u.MaterialProperty.MP_BASE_COLOR)
    if leaf:lib.connect_material_property(tex,'A',u.MaterialProperty.MP_OPACITY_MASK)
    else:
        norm=lib.create_material_expression(mat,u.MaterialExpressionTextureSampleParameter2D,-440,310)
        norm.set_editor_property('parameter_name','Detail')
        norm.set_editor_property('texture',u.load_asset('/Engine/EngineMaterials/DefaultNormal'))
        norm.set_editor_property('sampler_type',u.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        lib.connect_material_property(norm,'RGB',u.MaterialProperty.MP_NORMAL)
    rough=lib.create_material_expression(mat,u.MaterialExpressionConstant,-220,150)
    rough.set_editor_property('r',.87)
    lib.connect_material_property(rough,'',u.MaterialProperty.MP_ROUGHNESS)
    lib.set_material_usage(mat,u.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    lib.recompile_material(mat)
    u.EditorAssetLibrary.save_loaded_asset(mat)
